# Protocolo do online do LBP Karting (o que o `lbpk_server` implementa) — T-214

Autor: `lbpk-servidor`, 14/11/2026. Base: `docs/ONLINE_MAPA.md` (T-211). Este arquivo é a **especificação** a partir da
qual o servidor foi escrito. Cada fato tem a fonte.

**Marcas:**
- **[F]** observado no nosso EBOOT (`work/eboot/EBOOT_1.20.elf`, offset de arquivo) ou no fonte do RPCS3 da máquina.
- **[W]** lido no código público de um projeto da comunidade:
  - **Bombd** = https://github.com/ennuo/Bombd (branch `main`);
  - **PLGarage** = https://github.com/jackcaver/PLGarage (branch padrão).
  - Os números de linha vieram de leitura web resumida e valem **±2 linhas**. Onde não há linha, cito o método.
- **[I]** inferido. **[?]** não confirmado: a medir no O-2/O-3/O-4.

**Licença.** Bombd e PLGarage são AGPL-3.0. Este servidor é MIT. Deles só foram lidos fatos de protocolo: nomes, campos,
portas, ordem das mensagens e formatos. **Nenhuma linha de código deles foi copiada ou traduzida.** As definições de
serviço que servimos em `resources/*.xml` são geradas pelo nosso `playerconnect.py` a partir de uma tabela própria. Não
são os arquivos deles. O código de SSL3 e de tíquete vem do port irmão All-Stars (nosso ecossistema; ver o cabeçalho de
`ssl3.py` e `ticket.py`).

Nada foi baixado nem clonado. Os repositórios foram lidos pela web.

---

## 0. Como o jogo acha o servidor
| Fato | Fonte |
|---|---|
| O host de produção é `lbpk.ps3.online.scea.com` (ambiente `lbpk-prod`), e não há porta na tabela de ambientes | [F] `docs/ONLINE_MAPA.md` §2.1 (EBOOT `0x119afa8`) |
| A URL do PlayerConnect é montada como `http://%s:%d/%s` | [F] EBOOT `0x11f1050` |
| A porta do PlayerConnect é 10050 | [W] PLGarage `GameServer/appsettings.json` (`http://*:10050`) e `Models/Config/ServerConfig.cs:41`. **[?] porta real a medir no O-2.** |
| O endereço do bombd vem do PlayerConnect, pela chamada `server.select` com `server_type=DIRECTORY` | [F] EBOOT `0x11efdf8…0x11efe18` (`server_type`, `DIRECTORY`, `server_version`, `PlayerConnect requesting DirectoryInfo using VersionString[%s]`, `server.select`); [W] PLGarage `Controllers/Common/ServerController.cs:15-53` |
| No PC, o redirecionamento é `PS3_NET_HOSTS=lbpk.ps3.online.scea.com=<ip>;*.lbpk.ps3.online.scea.com=<ip>` | `docs/ONLINE_MAPA.md` §4.2 |

## 1. PlayerConnect (S1, HTTP)
### 1.1 Transporte
| Fato | Fonte |
|---|---|
| HTTP puro, sem TLS | [W] PLGarage `appsettings.json`. [F] o `cellSslCertificateLoader` do fork devolve 0 B (`docs/ONLINE_MAPA.md` §1-c), então HTTPS falharia [I] |
| Cliente do SDK 989services; o pedido sai com `Content-Type: application/xml; charset=utf-8` | [F] EBOOT `0x12a5c08`/`0x12a5c28` (`Content-Length`, `Content-Type`, `application/xml; charset=utf-8`) |
| O SDK lê os cabeçalhos de resposta `X-Status-ID` e `X-Status-Message` e aceita `application/xml`, `text/xml` e `application/json` | [F] EBOOT `0x12a5db8…` (`X-Status-ID`, `X-Status-Message`, `text/xml`, `application/xml`, `application/json`) |
| O PLGarage **não** manda `X-Status-*`; o status vai só no corpo. Nós mandamos os dois | [W] PLGarage `Startup.cs` (pipeline sem cabeçalho de status). Por que mandamos: [I] |

### 1.2 Envelope da resposta
```xml
<?xml version="1.0" encoding="UTF-8"?><result><status><id>0</id><message>Successful completion</message></status><response>…</response></result>
```
| Fato | Fonte |
|---|---|
| Raiz `result`, filhos `status` (`id`, `message`) e `response` | [W] PLGarage `Models/Response.cs` |
| Sucesso: `0` / `Successful completion` | [W] idem |
| Erro de sessão: `-130` / `The player doesn't exist` | [W] PLGarage `Implementation/Common/Session.cs`, `SessionController.cs` |
| Os dados vão em atributos | [W] PLGarage `Models/Response/*.cs` (`[XmlAttribute]`) |

### 1.3 Resolver: o jogo pede a definição de cada serviço antes de chamá-lo
| Fato | Fonte |
|---|---|
| Resolver embutido: `<resource name="Resolver" class="CNetServiceResolver"><request method="GET" url="resources/:id.xml"><param name="id" type="string"/></request></resource>` | [F] EBOOT `0x12a5698` |
| A definição é `<resource name=…>`, com `<request method url>`, `<param name type required>` e `<response>` | [F] EBOOT `0x12a59c8…0x12a5ea0` (`resource`, `name`, `param`, `required`, `type`, `file`, `service '%s' request did not include the required parameter '%s'`); [W] PLGarage `GameServer/GameResources/session.login_np.xml`, `server.select.xml`, `preferences.update.xml` |
| O SDK também conhece um agregado `<services vMajor= vMinor=>` | [F] EBOOT `0x12a59c8…0x12a5a18` (`services`, `vMajor`, `vMinor`, `service definition file does not define a <services> element`). Nós servimos o agregado em `resources/services.xml`, `Resolver.xml` ou um id com cara de UUID [I]. **[?] qual id o jogo pede: O-2.** |
| O PLGarage serve `GET /resources/<nome>.xml` como arquivo estático, um por serviço, sem agregado | [W] PLGarage `Program.cs:94` (`UseWebRoot("GameResources")`), `Startup.cs:122-124` (`RequestPath="/resources"`) |
| Os nomes dos serviços têm ponto, como `session.login_np`, `session.ping`, `session.set_presence`, `session.logout`, `preferences.update`, `server.select`, `policy`, `content_urls` e `profanity_filters` | [F] EBOOT `0x11ef0e0…0x11f1c18` |

Definições que o `lbpk_server` serve. O `url` vem da definição do PLGarage [W]; o `session.logout` é [I], porque o PLGarage não
tem a rota.

| Serviço | Método | `url` | Parâmetros |
|---|---|---|---|
| `session.login_np` | POST | `session/login_np.xml` | `platform`, `ticket` (binary), `hmac`, `console_id` |
| `session.ping` | POST | `session/ping.xml` | — |
| `session.set_presence` | POST | `session/set_presence.xml` | `presence` |
| `session.logout` | POST | `session/logout.xml` [I] | — |
| `policy.view` | GET | `policies/view.xml` | `policy_type`, `platform`, `username` |
| `policy.accept` | POST | `policies/:id/accept.xml` | `id`, `username` |
| `preferences.update` | PUT | `preferences.xml` | `preference[language_code]`, `preference[timezone]`, `preference[region_code]`, `preference[domain]` |
| `server.select` | POST | `servers/select.xml` | `server_type`, `server_version` |
| `content_url.list`, `announcement.list`, `profanity_filter.list` | GET | `content_urls.xml`, `announcements.xml`, `profanity_filters.xml` | — (respondemos lista vazia) |

Os nomes de parâmetro do lado do jogo [F] estão no EBOOT `0x11ef270…0x11ef3e0`:
- `preference[language_code]`, `preference[timezone]`, `preference[region_code]`, `preference[domain]`, `preferences.update`;
- `username`, `password`, `platform`, `PS3`, `console_id`, `session.login_console`, `ticket`, `hmac`, `session.login_np`, `session.logout`.

### 1.4 Login (`session.login_np`)
| Fato | Fonte |
|---|---|
| Parâmetros `platform`, `ticket`, `hmac`, `console_id` | [F] EBOOT `0x11ef348…0x11ef3e0`; [W] PLGarage `SessionController.cs:13-15` |
| O PLGarage lê o `ticket` como **Base64** (tira `\n`/`\0` do fim). A definição diz `type="binary"` | [W] PLGarage `Implementation/Common/Session.cs` (`Login`), `GameResources/session.login_np.xml`. **[?] binário cru (multipart) ou Base64: O-3.** Aceitamos os dois (`playerconnect.decode_ticket`) |
| O `hmac` é ignorado | [W] PLGarage `Session.cs` (`Login`) |
| Resposta `<login_data player_id player_name presence platform login_time ip_address/>` | [W] PLGarage `Models/Response/LoginData.cs:5-18` |
| O jogo lê `login_data`, `player_name` e `session_id`; o log é `Accountname[%s] PlayerConnectId[%d] is now logged in with session[%s]` | [F] EBOOT `0x11f1280…`. Por isso mandamos também o atributo `session_id` [I] |
| Sessão nas chamadas seguintes: no PLGarage é o cookie `Token` (JWT) | [W] PLGarage `Startup.cs:41-42`, `SessionController.cs:24,48` |
| Nós usamos o cookie `playerconnect_session_id=<uuid>` e, como reserva, o último login do mesmo IP | [I]; o nome do cookie não importa para o cliente, que devolve o que recebeu |
| A plataforma de PS3 vai como texto `PS3` | [F] EBOOT `0x11ef348…` (`platform`, `PS3`); [W] PLGarage `Models/PlayerData/Platform.cs:5-9` |

### 1.5 Ping, presença, EULA e preferências
| Fato | Fonte |
|---|---|
| `session.ping` sem parâmetros; resposta vazia | [F] EBOOT `0x11ef0e0`; [W] PLGarage `SessionController.cs:37-51` |
| `session.set_presence` com `presence` | [F] EBOOT (`presence`, `session.set_presence`); [W] PLGarage `SessionController.cs:29-35`; valores em `Models/PlayerData/Presence.cs:5-17` |
| EULA: `<policy id name is_accepted>texto</policy>`; aceitar em `policies/:id/accept.xml` | [F] EBOOT `0x11f1c08` (`policy`, `is_accepted`); estados `DOWNLOADING_EULA`, `MARKING_EULA_ACCEPTED` (`docs/ONLINE_MAPA.md` §2.2); [W] PLGarage `PoliciesController.cs:25-106` |
| Preferências: resposta com `ip_address`; o jogo loga `onSetPreferences returns external IP %s` | [F] EBOOT `0x11f1228` (`onSetPreferences`, `preferences`, `ip_address`) |
| O elemento da resposta das preferências: a definição diz `preferences`, o código do PLGarage serializa `preference` | [W] PLGarage `GameResources/preferences.update.xml` × `Models/Response/Preference.cs:5`. Usamos `preferences`, porque é a string do EBOOT [F] `0x11f1228`. **[?] O-3** |

### 1.6 `server.select` (o endereço do bombd)
Nossa resposta:
```xml
<server address="IP" port="10501" server_private_key="" server_type="DIRECTORY" session_uuid="UUID"><ticket expiration_date="…" player_id="N" session_uuid="UUID" signature="…" username="NOME"/></server>
```

| Fato | Fonte |
|---|---|
| Elementos `server` e `ticket`, com estes atributos | [W] PLGarage `Models/Response/Server.cs:5-35`, `ServerController.cs:35-52`; [F] EBOOT `0x11f1700`/`0x11f1710` (`server`, `address`, `port`, `session_uuid`) |
| `expiration_date` no formato `ddd MMM dd hh:mm:ss zzz yyyy` | [W] PLGarage `ServerController.cs:48` |
| `signature` é fixa no PLGarage, sem assinatura de verdade | [W] PLGarage `ServerController.cs:49`. Nós mandamos zeros [I] |
| O `session_uuid` é o mesmo do login; o jogo leva para o bombd como `SessionUUID` | [W] PLGarage `ServerController.cs`; [F] EBOOT `0x1155168` (`SessionUUID` entre os parâmetros do `startConnect`) |

## 2. SSL do bombd
### 2.1 Versão, cifra e certificado
| Fato | Fonte |
|---|---|
| O servidor só aceita SSL 3.0, sem certificado de cliente | [W] Bombd `Protocols/TCP/SslConnection.cs` (~L57, `SslProtocols.Ssl3`, `clientCertificateRequired: false`) |
| Cifra RC4-MD5 | [W] Bombd `README.md` (o jogo exige SSL3 + RC4-MD5) |
| Nós preferimos `0x0004` RC4-MD5 e aceitamos `0x0005` RC4-SHA | Nossa escolha |
| Certificado RSA 2048 com assinatura SHA-256, por limitação do cliente SSL do jogo | [W] Bombd `README.md` |
| O nosso certificado é autoassinado, gerado na 1ª execução em `lbpk_server/dados/` (fora do git): CN `lbpk.ps3.online.scea.com`, `CA:TRUE` | `cripto.load_or_create`; conferido com `openssl x509`/`verify` (OK) |
| O SSL do jogo é próprio ("SCRT SSL Library"), com CA embutida "SCERT Root Authority" | [F] EBOOT `0x11eb060`, `0x11f6db1` (`docs/ONLINE_MAPA.md` §2.3) |
| **O cliente pode recusar o nosso certificado.** É o **primeiro ponto a medir no O-4**. No All-Stars, o cliente SCERT aceitou certificado autoassinado; a checagem de raiz, quando existe, é uma checagem de flags no código SCERT recompilado | `docs/ONLINE_MAPA.md` §2.3, §4.3 O-4. **[?]** |
| Handshake SSL3 (RFC 6101): ClientHello v2 ou v3; ServerHello + Certificate + ServerHelloDone; ClientKeyExchange RSA PKCS#1 v1.5 sem prefixo de tamanho; CCS + Finished (MD5+SHA1 com pad1/pad2); registros RC4 + MAC SSLv3 | `ssl3.py` (do All-Stars, provado contra o cliente SSL de um jogo PS3 de 2012). Python sem OpenSSL: o `openssl` 3.5 da máquina não tem SSL3/RC4, então não serve de oráculo [F] |

### 2.2 Lado do jogo
| Fato | Fonte |
|---|---|
| Socket próprio: `netcodePS3PlatSSLClientSocket::Connect … socket()/connect failed sys_net_errno` | [F] EBOOT `0x11eae30` |
| No PC, o runtime só precisa dos sockets reais (`PS3_NET_ONLINE`). O TLS roda no código recompilado | `docs/ONLINE_MAPA.md` §2.3 |

## 3. bombd (S2): enquadramento, transação e diretório
### 3.1 Quadro TCP (depois do SSL)
| Offset | Tam. | Campo |
|---|---|---|
| 0 | 4 | tamanho, u32 **big-endian** = 20 + payload (com o 0x00 final) |
| 4 | 16 | "MD5 digest": zeros, ninguém confere |
| 20 | 1 | tipo: 97 `KeepAlive`, 100 `ReliableNetcodeData` (o XML) |
| 21 | 1 | origem: o servidor manda `0xFE` |
| 22 | 2 | destino: o servidor manda `0xFFFF` |
| 24 | n | payload XML em UTF-8, terminado em `0x00` |

| Fato | Fonte |
|---|---|
| Layout do cabeçalho e valores de origem e destino | [W] Bombd `Protocols/TCP/SslConnection.cs` (comentário ~L16-26, `Send` ~L122-160, `DoBlockAndReceive` ~L162-225) |
| Valores dos tipos | [W] Bombd `Protocols/PacketType.cs` |
| Quem fala primeiro é o cliente | [W] `SslConnection.cs` |
| O keepalive do servidor sai uma vez após 3 s; depois, só em resposta a um keepalive do cliente | [W] `SslConnection.cs` (`KeepAliveFrequency`, ~L16, ~L61-62, ~L119, ~L219) |
| Payload máximo de 8192 no Bombd. Nós aceitamos até 64 KiB e lemos em laço (o Bombd exige os 24 B numa leitura só) | [W] `SslConnection.cs` ~L170-188 |
| **[?]** O jogo pode conferir o MD5 do cabeçalho | Medir no O-4: se o jogo descartar as respostas, este é o suspeito |

### 3.2 NetcodeTransaction (XML)
Formato que o **jogo** escreve [F]:
- EBOOT `0x1158e60`: `<service name="%s"><transaction id="%d" type="%s"><method> %s`
- EBOOT `0x1158eb0`: `<param><name> %s </name><value> %s </value></param>`
- EBOOT `0x1158ef0`: `</method></transaction></service>`
- Tipos `TRANSACTION_TYPE_REQUEST`/`_REPLY` (`0x1159ee0`/`0x1159f00`).
- **Os `<param>` ficam DENTRO de `<method>`**, depois do nome do método.

O parser do jogo conhece os elementos `service`, `name`, `error`, `transaction`, `id`, `type`, `method`, `param` e `value` [F]
(EBOOT `0x1158f00…0x1158f90`). Erro: `<error>texto</error>` dentro de `<method>` [W] (Bombd `Types/Services/NetcodeTransaction.cs`, `MakeResponse`).

| Fato | Fonte |
|---|---|
| A resposta copia `id` e método e troca o tipo para `TRANSACTION_TYPE_REPLY` | [W] Bombd `NetcodeTransaction.cs` (`MakeResponse`) |
| Nomes de parâmetro repetidos são unidos por vírgula (o `guest` no Karting) | [W] Bombd `NetcodeTransaction.cs` (parse) |
| Valores binários vão em Base64 | [W] Bombd `NetcodeTransaction.cs` (`SetObject`) |

Exemplo do que o `lbpk_server` troca (uma linha por mensagem):
```xml
<service name="connect"><transaction id="1" type="TRANSACTION_TYPE_REQUEST"><method> startConnect <param><name> SessionUUID </name><value> 0b6f… </value></param>…</method></transaction></service>
```

### 3.3 Handshake `connect`
1. `connect:startConnect`. Parâmetros que o jogo pode mandar [F], de EBOOT `0x1155080…`: `TitleId`, `Platform`, `Environment`,
   `Region`, `Language`, `NetcodeLibVersion`, `SessionKey`, `SessionUUID`, `NPTicket` e `username`.
   - [W] Bombd `Core/BombdService.cs` (`Login`):
     - `NPTicket` é o tíquete em Base64.
     - `SessionUUID` identifica a sessão do PlayerConnect.
     - Sem ele, `SessionKey` é Base64 de 4 bytes, int32 big-endian.
     - Erros: `ticketParseFail`, `invalidTicket`, `notLoggedIn`, `ticketMismatch`, `alreadyLoggedIn`, `unknownGameServiceId`.
   - Sucesso → estado `timeSyncRequest`. Método errado → desconecta [W] (`Protocols/ConnectionBase.cs`, `ParseConnectTransaction`).
2. `connect:timeSyncRequest`, sem parâmetros. Resposta `serverTime` = relógio em ms como int32 com sinal, com wrap
   [W] (Bombd `ConnectionBase.cs` `HandleTimeSync`; `Helpers/TimeHelper.cs` ~L8-17). O jogo tem `serverTime` e `GetServerTime` [F] (EBOOT `0x1155280`).
3. `logClientMessage` é respondido vazio em qualquer estado [W] (`ConnectionBase.cs`).

**No `lbpk_server`:**
- A sessão é procurada por `SessionUUID`; depois por `SessionKey`, que é a `chave` int32 da sessão.
- **Modo leniente (padrão):** sem sessão conhecida, o servidor cria uma com o online id do tíquete e registra um aviso.
- `--estrito` exige o login do S1. O cliente de teste roda em estrito, para provar que a sessão do S1 chega ao S2.

### 3.4 Resposta do `startConnect`
| Campo | Valor no `lbpk_server` | Fonte |
|---|---|---|
| `bombd_version` | `3.2.8` | [W] Bombd `BombdService.cs` (`Login`); o jogo só imprime: [F] EBOOT `0x1155230` `netcode:  connected to bombd %s:%s version=%s svnrev=%s build_date=%s OS=%s` |
| `bombd_builddate`, `bombd_OS` (`1`) | data, `1` | [W] idem; [F] EBOOT `0x1155080…` (`bombd_builddate`, `bombd_revision`, `bombd_OS`) |
| `bombd_ServerIP`, `bombd_ServerPort` | IP anunciado e porta do serviço | [W] idem |
| `serveruuid`, `clusteruuid` | UUIDs gerados a cada start | [W] idem; `BombdServer.cs` ~L43 |
| `username`, `userid` | da sessão | [W] idem; [F] EBOOT (`userid`) |

O `MMConfigFile`/`MMConfigFileSize` só existe no `gamemanager` (S3) [W].

### 3.5 Diretório: `directory:getServiceList`
Sem parâmetros. Resposta com dois parâmetros, `ClusterUUID` e `servicesList`, que é o Base64 de um blob [W]
(Bombd `Services/Directory.cs` L12/L18, `Types/Directory/ClusterInfo.cs`). O jogo lê `ClusterUUID`, `servicesList`, `RUDP` e
`TCP` [F] (EBOOT `0x11545e8…`).

**Blob, todo big-endian.** `string` = int32 (n+1) + n bytes ASCII + `0x00`; string vazia = int32 0.
[W] Bombd `Serialization/NetworkWriter.cs`, `ClusterServiceList.cs` ~L7-17, `ClusterService.cs` L10-14, `ServiceInstance.cs` L14-22.

```
repetir por serviço (máx. 8):  string nome | int32 nInstâncias | nInstâncias × instância
  instância: string host | string uuid | string porta (decimal em TEXTO) | string protocolo ("TCP"/"RUDP") | int32 ordem (0) | int32 key
preenchimento: 8 × (8 − nServiços) bytes zero
```

| Fato | Fonte |
|---|---|
| `key` = chave de sessão de quem pediu | [W] `Directory.cs` ~L26-43 |
| O mesmo `key` volta como `SessionKey` nos outros serviços | [I], a confirmar no S3 |
| Os serviços anunciados são todos os registrados, iguais para Karting e ModNation | [W] `Directory.cs`, `Program.cs` L21-24 |
| O `gameserver` (RUDP 50002) provavelmente **não** entra na lista | [W-?] |

### 3.6 Portas
| Serviço | Porta | Proto | Fonte | No `lbpk_server` |
|---|---|---|---|---|
| `directory` | 10501 | TCP+SSL3 | [W] Bombd `Services/Directory.cs` L12 | **S2, no ar** |
| `gamemanager` | 10505 | TCP+SSL3 | [W] `Services/GameManager.cs` L19 | anunciado; servidor no S3 |
| `matchmaking` | 10510 | TCP+SSL3 | [W] `Services/Matchmaking.cs` L15 | anunciado; servidor no S4 |
| `gamebrowser` | 10412 | TCP+SSL3 | [W] `Services/GameBrowser.cs` L16 | anunciado; o Karting fala `gamebrowser` pelo `gamemanager` [W] (`BombdService.OnNetcodeData`) |
| `gameserver` | 50002 | RUDP | [W] `Services/GameServer.cs` L19 | S5 |

## 4. Tíquete NP
| Fato | Fonte |
|---|---|
| Formato 2.1: u32 versão `0x21010000` \| u32 tamanho \| nós `u16 tipo \| u16 tamanho \| dados`; corpo no blob `0x3000`, assinatura no `0x3002` | [F] RPCS3 `rpcs3/Emu/NP/np_handler.cpp:357-392` (só aceita 2.1); campos por posição em `:145-231` |
| Ordem dos campos do corpo: serial bin20, issuer u32, issued time, expires time, user_id u64, online_id bstring32, region bin4, domain bstring4, service_id bin24, status u32 | [F] `np_handler.cpp:145-231`; o `ticket.py` do All-Stars gera nessa ordem |
| O leitor do `lbpk_server` procura por tipo e tamanho, para tolerar 3.0/4.0 | [I] |
| O placeholder de hoje do fork é 256 B, `ASBRLOCL` + online id em +8 | [F] `src/ps3recomp/libs/network/sceNp.c:357-389` |
| Service id do Karting: `UP9000-BCUS98254_00` | [F] EBOOT `0x119b050…` (`docs/ONLINE_MAPA.md` §2.1) |
| O Bombd tira o title id de `ServiceId[7..^3]` → `BCUS98254` | [W] Bombd `BombdService.cs` (`Login`), `Helpers/PlatformHelper.cs` (lista de 16 title ids do Karting) |
| Issuer `0x100` = PSN; `0x33333333` ou assinatura `RPCN` = RPCN | [W] Bombd `BombdService.cs` (`Login`) |
| **A assinatura não é verificada** (servidor local, decisão da T-214). O PLGarage verifica ECDSA com a chave da Sony | [W] PLGarage `Utils/LbpkSigningKey .cs` |
| O formato definitivo que o runtime vai gerar é combinado com a `lbpk-np` (R4) | hub #1970 |

## 5. O que o cliente de teste prova (`python -m lbpk_server.cliente_teste`)
Os passos 1–4 do §1 e o §3. O resultado medido está em `coord/inbox/lbpk-servidor.md` (T-214).

**O que ele NÃO prova:**
- que o jogo pede estes caminhos (O-2);
- que o SSL do jogo aceita o nosso certificado (O-4);
- que o jogo aceita o enquadramento e o XML do servidor (O-4).

É o nosso cliente falando com o nosso servidor. Os formatos do jogo vêm do EBOOT [F], mas a ordem e as escolhas
marcadas [I]/[?] só o jogo confirma.

## 7. Partida: lista, reserva, joinGame e gameserver (T-267; RE estática do EBOOT 1.20, ainda sem prova com o jogo)

[F] = visto no código (func), [I] = inferido. Fonte: subagentes de RE, 15/11; trechos no scratchpad da sessão lbpk-online.

### 7.1 Lista de jogos (`gamebrowser:listGamesMatchmaking`, pela conexão do gamemanager)
- `serverGameListHeader`/`serverGameList` em pares (um por servidor), base64; str = u32 BE tamanho + bytes + **zero**
  (o tamanho conta o zero, como o `WriteStringMember` do mnrserveremu; sem o zero o jogo copia o nome sem terminador e
  manda lixo no `reserveSlotsInGameForGroup`, run o4p).
- Cabeçalho [F func_00191C00/func_0019176C]: u32 numJogos, u32 0, str clusterUUID, str host_ip (≤0x20), str host_port
  (≤0x0C), str serverUUID. **serverUUID = o `serveruuid` do startConnect do gamemanager**, senão o cliente faz
  `registerSessionKeyWithTargetBombd` e reconecta em host_ip:host_port.
- Registro [F func_00191A58/func_001915AC]: u32 numJogadores, u32 ?, numJogadores × {str nome, u32 convidados ≤8, str…},
  str gamename (≤0x1F), str dono, u32 numAtributos (≤32), pares str/str, u32 final. Leitura sem checar o fim do buffer.
- Aceite [F func_001A844C]: tam do grupo ≤ `__MAX_PLAYERS` (**obrigatório**; sem ele = 0 = recusado), ≤ maxmatchsize,
  qualidade ≥ threshold[s] e tam ≥ matchsize[s]. 0 jogos ou nenhum aceito → `noGamesAvailable`; no Quick Play isso é a
  falha "The matchmaking session failed for some reason.".
- MMConfig: a tabela de MatchSizeDecaySetting precisa de entradas até maxmatchsize-1 (func_001A5F40).
- **Nota da partida [F]** (GetMatchQuality func_001A54A8): começa em 0.0 (const 0x648A8) e só soma o `weight` dos
  `<AdvancedFilter name weight absolute>` que casam com o atributo da partida (valor do jogador = `PossibleValue` com
  `default="true"`, ou `_ANY` = casa sempre). O avaliador (`ncMatchmakingEvalGames`, func_001A9020) escolhe a maior nota
  **> 0.0**; sem filtro nada é escolhido e o jogo chama um vtable nulo (NULL_CALL lr=0x001A9190, runs o4l/o4m).
  **O valor do `PossibleValue` é o TEXTO do elemento** (`<PossibleValue default="true">OPEN</PossibleValue>`; o parser
  func_001A6BF8 só lê o atributo `default`). Outras tags: `NumberPreference range`, `LonelinessReductionMultiplier`.

### 7.2 Entrar
1. C→S `gamemanager:reserveSlotsInGameForGroup` (clusterUUID, serverUUID, gamename, username, numSlots) → REPLY
   `reservationKey` (não vazio). Erro → próximo candidato.
2. C→S **`temp_gamemanager`**`:joinGame` (gamename, reservationKey, guest…) na MESMA TCP → REPLY (mesmo serviço) com
   `listenIP`, `listenPort`, `hashSalt` e `sessionId` (decimais, < 2^31). Erro → `failureGettingDirectServerInfo`.
3. O cliente abre o RUDP (§8) em listenIP:listenPort.
4. S→C REQUEST `gamemanager:joinGameCompleted` (gamename igual ao do joinGame, gamebrowsername, gameid, numplayerslist,
   **playerlist obrigatório** — base64 de entradas de 0x34 B, pode ser "", attributes opcional) em até 60 s
   (`failedEstablishDirectConnectionTimeout`). **Entrada do playerlist [F func_00197814 → func_0019B630]:** 0x34 B BE,
   +0 u32 playerid, +4 u32 userid, +8 nome (0x24 B com zero), +0x2C u32 convidados, +0x30 u32 0. **Vazia derruba o jogo**
   (NULL_CALL lr=0x0062DD94, o4q); com o próprio jogador ele carrega (`LOADING.GFX`, o4r).
   Depois o cliente manda ao **host** (0x66 destino 0xFE, 0x65 destino 0xFFFE) e espera resposta: numa partida sem host
   ele fica no LOADING (o4s). Por isso a partida do servidor ficou opcional (`LBPK_JOGO_DO_SERVIDOR=1`).
### 7.3 Hospedar
- C→S `gamemanager:hostGame` (guest, attributesCount, attributes) [F func_00196C90, estado `DoRequestGameHostInfo`] →
  servidor responde como no joinGame (listenIP/listenPort/hashSalt/sessionId) [I], o host faz o RUDP e recebe
  joinGameCompleted com ele na playerlist; a partida entra na lista com ele de dono. O S5 repassa por partida: 0xFE/0xFFFE
  ao dono, 0xFF/0xFFFF a todos.
- **O Quick Play não hospeda** com lista vazia (o4t: "matchmaking failed"). Hospedar deve vir de "Online Play" (Settings)
  ao jogar uma pista: `matchmaking:beginMatchmaking` → sem jogo → `hostGame` [I, a provar].

5. Avisos seguintes (todos com gamename): `playerJoined` (playername, playerid, userid, numGuests), `playerLeft`/
   `kickedFromGame` (playername, reason), `gameShutdown`, `updatedAttributes`.

## 8. RUDP do gameserver (S5, `gameserver.py`)
Big-endian; tempo = ms u32. Byte 0 = tipo [F ProcessPacket func_001B0BAC]:

| tipo | tam | campos | proteção |
|---|---|---|---|
| 0x60 RESET | 20 | [4..7] seq, [12..15] 0x012DFC36 | — |
| 0x61 KEEPALIVE | 16 | [4..7] now, [8..11] now | — |
| 0x62 SYN | 20 | [2..3] HMAC16, [4..7] seq, [8..11] sessionId, [12..15] 0x012DFC36, [16..19] seq inicial dos 0x66 | HMAC16 |
| 0x63 ACK | 16 | [1] tipo confirmado, [4..7] seq, [8..11] now de quem manda | — |
| 0x64 XML | 16+n | [1] 1 = último fragmento, [2..3] id msg, [4..7] seq, [8..11] HMAC32, [16..] ≤0x400 | HMAC32 |
| 0x65 jogo n/conf. | 8+n | [1] remetente, [2..3] destino (0xFFFF todos), [4..5] n, [6..7] HMAC16 | HMAC16 |
| 0x66 jogo conf. | 16+n | [1] rem., [2] dest. (0xFF todos), [3] bit7 último + tam bits16..22, [4..7] seq, [8..9] id, [10..11] tam, [12..13] HMAC16, [14..15] n | HMAC16 |

- **HMAC (não é o RFC):** k = hashSalt u32 BE (4 B); A = MD5((k^0x5c)+dados); B = MD5((k^0x36)+A); 16 bits = XOR das
  palavras LE de 16 bits de B; 32 bits = XOR das palavras LE de 32 bits; gravado BE; campo zerado no cálculo [F
  func_001ACB54/func_001ACDA0].
- **Aperto de mão:** C→S SYN (seq C0, sessionId, G0); S→C ACK(0x62, C0); S→C SYN-ACK (seq S0); C→S ACK(0x62, S0).
  O **primeiro 0x64 do servidor usa seq = S0** (o cliente grava S0 como próximo esperado, sem +1). O próximo 0x64 esperado do
  cliente é C0+1; o próximo 0x66, G0.
- Camada de cima = XML do bombd (encode_transacao + byte zero), sem o quadro TCP: `connect:startConnect` (resposta sem erro;
  com `gameserver` presente o cliente não lê bombd_*), `connect:timeSyncRequest` → `serverTime`.
- ACK a cada 0x61/0x62/0x64/0x66 recebido. Reenvio 500/700/1400/4000 ms sem limite; SYN desiste em 10 s; keepalive a cada
  10 s; 60 s sem nada → reset.
- Dados de corrida: 0x65/0x66 com [1] = id do remetente; o servidor repassa aos outros da sessão [I]; conteúdo não decodificado.

## 6. Lacunas
1. Porta e primeiro caminho HTTP reais (O-2).
2. Id do `resources/:id.xml` agregado (`services`? title UUID?) (O-2).
3. Tíquete no login: Base64 ou binário cru (O-3).
4. `preferences` × `preference` (O-3).
5. Certificado aceito pelo SCERT (O-4).
6. O MD5 do cabeçalho do quadro é conferido? (O-4).
7. `session_id` no `login_data`: é atributo ou outra fonte? (O-3).

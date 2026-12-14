# Ensaio OSINT real da V3 · Fortinet

Executado em 12/12/2026, das 18:56 às 19:01 UTC, com `node scripts/ensaio-osint.mjs --publico --capturas`, em base descartável (`.local/ensaio-osint/<data>`), separada do banco principal. Alvo: a organização Fortinet, fabricante público de produtos de segurança, escolhida por ter perfil institucional, catálogo de vulnerabilidades exploradas e feed oficial de avisos. Nenhuma pessoa foi alvo e nenhum sistema da Fortinet foi consultado diretamente. Houve apenas leitura de fontes públicas e do feed RSS oficial, com robots.txt respeitado.

Missão: domínio `fortinet.com`, produtos FortiOS, FortiManager e FortiWeb, feed `filestore.fortinet.com/fortiguard/rss/ir.xml`, 2 requisitos próprios, 2 hipóteses concorrentes, cadência de 24 h e 2 rodadas. A rodada 2 foi acionada por "Coletar agora". O servidor foi encerrado à força após 4 etapas da rodada 2 e reiniciado sobre a mesma base. A rodada retomou do ponto em que parou.

## Resultado

| Métrica | Valor |
| --- | --- |
| Rodadas | 2 de 2 concluídas; reinício no meio da rodada 2 recuperado |
| Consultas externas | 44 de 46 autorizadas (22 por rodada); KEV da rodada 2 servido do cache |
| Itens | 210 (A 121 · B 25 · C 44 · D 20) |
| Fontes | NVD 86, GDELT 41, KEV 34, feed oficial 20, Hacker News 20, OpenAlex 3, Wikipedia 2, Wikidata, RDAP, Wayback, EPSS |
| Requisitos | 7 de 7 respondidos (5 padrão e 2 próprios) |
| Exposição | 33 CVEs no KEV, 14 com uso em ransomware, 3 nos últimos 90 dias, 16 com CVSS ≥ 9, 19 com EPSS ≥ 50% |
| Entidades e relações | 56 e 63, sem pessoas |
| Contrainteligência | Reprodução de manchetes, fonte única no perfil, exploração ativa |
| Interface | 18 capturas (desktop e celular), axe e overflow sem falhas |
| Custo | US$ 0; IA somente local |

Produto completo: [produto-fortinet.md](produto-fortinet.md). Dados: [ensaio-osint.json](ensaio-osint.json).

## O que falhou ou ficou limitado

- O GDELT respondeu HTTP 429 às consultas de volume e tom, e na rodada 2 também à lista de artigos. O retorno pela API de contexto (últimas 72 h) trouxe os artigos, e as falhas ficaram registradas como notas da rodada.
- A síntese da IA local não passou na conferência de citações e valores nas duas rodadas, então o produto usa os julgamentos determinísticos.
- A matriz ACH empatou as duas hipóteses em inconsistência 0 e o produto declara isso. Decidir entre "concentra-se no FortiOS" e "distribui-se por vários produtos" exige contagem e julgamento humano.
- A receita da Wikidata aparece com valor de 2015 (o valor preferencial da fonte).
- Ativo próprio real (DNS, CT, cabeçalhos) não foi validado: exige domínio do proprietário com TXT.

## Capturas

01 início · 02 assistente · 03 prévia e autorização · 04 rodada em coleta · 05 síntese · 06 perfil e cronologia · 07 exposição · 08 contrainteligência · 09 entidades · 10 hipóteses · 11 fontes · 12 rodadas · 13 produto · 14–15 celular · 16 rodadas após reinício · 17 síntese da rodada 2 · 18 página Inteligência.

# Conferência de fontes

O Moki compara declarações de materiais selecionados na mesma pesquisa. A ferramenta local de classe A usa somente o texto já extraído. Não precisa de conta, rede, chave, modelo de linguagem ou pacote adicional. Cada resultado é uma **inferência para revisão**. A diferença pode refletir uma atualização, uma mudança de escopo ou um erro de registro. Cabe ao analista decidir qual versão é aplicável.

## Exemplo da demonstração

No boletim fictício, a linha 5 indica a segunda coleta em **18 de novembro**. Na ata, a linha 4 indica **21 de novembro** para a segunda coleta. A conferência gera um único item “Datas a conciliar · segunda coleta”, com os nomes dos arquivos, as linhas, os dois identificadores e confiança baixa. O ano não aparece nessas duas expressões. Datas presentes em outras frases não são usadas para completá-las.

Para avaliar, abra as duas fontes originais e confira o ano, o local e a versão do cronograma. Pergunte se a ata registra uma remarcação. Guarde uma confirmação posterior como evidência separada.

## Perfis de entrada

A comparação privilegia precisão em vez de cobertura. Os localizadores contam as linhas do texto extraído a partir de 1, incluindo linhas vazias. Eles podem diferir das linhas visuais de uma página PDF ou de uma tabela DOCX.

| Formato | Regras |
| --- | --- |
| TXT, MD, HTML, HTM, DOCX e PDF | Linhas úteis de até 640 caracteres. Procura declarações completas em português e pares como `Vagas: 12` ou `Custo = R$ 80,50`. Reconhece itens simples de lista e negrito Markdown. |
| JSON | Objeto plano com até 128 chaves simples e valores escalares. Chaves escapadas ou estruturas aninhadas ficam de fora. O localizador aponta à linha da chave. Exemplo `{"segunda_coleta":"2026-11-18","vagas":12}`. |
| CSV | Uma linha física por registro, conforme o extrator do Moki. Aceita os cabeçalhos `evento,data`, `indicador,valor`, `indicador,valor,unidade`, `chave,valor` ou `campo,valor`. Também aceita o separador ponto e vírgula e tabulações. |
| RSS, Atom e XML | Fora da comparação. A data de publicação do item poderia ser interpretada incorretamente como data do evento. Continuam disponíveis para pesquisa individual. |

### Datas

O [vocabulário de eventos](../../server/capabilities/compare.py) inclui coleta, entrega, reunião, visita, medição, inspeção e outros eventos com ordinal de primeiro a décimo. Também aceita entrega final, reunião de abertura ou encerramento e início ou fim das obras. Rótulos simples como “coleta” não identificam um evento específico. O extrator aceita frases como “A primeira entrega está prevista para 18 de novembro de 2026”, “A ata indica 21/11/2026 para a primeira entrega” e “1ª entrega em 2026-11-21”.

A regra exige uma única data válida por declaração. Compara anos iguais ou duas menções sem ano. Uma indicação sem ano e outra com ano não formam par. Não se deduz período por proximidade entre frases. Datas com ano e evento explícitos geram confiança média. Nos demais casos a confiança é baixa.

### Valores

A regra exige o mesmo indicador e a mesma unidade. O vocabulário cobre, por exemplo, vagas, amostras, sensores, orçamento, preço, peso, área e temperatura. Metadados como página, versão e identificadores pessoais não são indicadores. Aceita até sete dígitos inteiros e até duas casas decimais no texto. Vírgula e ponto podem separar decimais. Agrupadores de milhar, faixas e unidades desconhecidas ficam de fora. A unidade `kg` não é convertida em `g`. Símbolos correntes de moeda e os códigos BRL, USD e EUR têm equivalências explícitas.

Quando declarados como campos, projeto, período, ano, data, fase, turma, edição, local, região, setor, campanha e município precisam coincidir entre os documentos. Se houver dois contextos distintos para o mesmo campo em uma fonte, ela fica de fora. Duas leituras divergentes de uma mesma medida no documento retiram essa medida da comparação. Quando o contexto não está declarado, ainda pode haver homônimos ou períodos distintos. Confira o recorte original.

## Contrato e proteção

A função pura `compare(records)` em [compare.py](../../server/capabilities/compare.py) recebe uma lista de zero a oito objetos, cada um com exatamente `id` (UUID único), `name` (nome simples com extensão suportada) e `text` (texto não vazio com até 100.000 caracteres). O Core verifica escopo, autorização e vínculo ao projeto antes do processo isolado. Registros inválidos geram `Invalid` sem reproduzir a entrada.

A saída contém até seis objetos com `title`, `detail`, `classification`, `source`, `confidence`, `severity` e `document_ids`. A classificação é `inference`, a severidade é `low` e os dois IDs distintos seguem a ordem citada. Não há `document_id` nem `tool` no retorno da função. O Core associa os vínculos ao persistir a inferência. O índice agrupa por indicador e unidade ou por evento e ano, além de contexto explícito. Prioriza datas. Seleciona apenas o primeiro par divergente de cada grupo na ordem recebida, sem produzir todas as combinações possíveis.

O resultado usa rótulos de vocabulário fechado e valores normalizados. Não copia frases, links ou campos pessoais livres. Nomes documentais reconhecidos como `boletim.txt` e `ata.md` aparecem no localizador. Outros nomes recebem um alias como “Fonte 1 (txt)”, mantendo o vínculo por ID. Isso limita divulgação acidental, mas os dados originais continuam sensíveis. A ausência de um item significa apenas que as regras não selecionaram uma diferença.

## Bases técnicas e verificação

O [modelo de proveniência PROV-DM do W3C](https://www.w3.org/TR/prov-dm/) orientou a separação entre fontes e registro derivado. A implementação reaproveita [Unicode e normalização em Python](https://docs.python.org/3.12/library/unicodedata.html), [datas de calendário](https://docs.python.org/3.12/library/datetime.html) e [Decimal](https://docs.python.org/3.12/library/decimal.html). A proteção contra sequências extensas de marcas combinantes foi inspirada na [seção 13 do Unicode UAX #15](https://www.unicode.org/reports/tr15/#Stream_Safe_Text_Format). O limite local de 30 marcas consecutivas é uma precaução antes de normalizar, sem alegação de conformidade integral ao padrão.

Na raiz do Moki, execute a [suíte de amostras sintéticas](../../tests/test_compare.py).

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_compare.py -q
```

Em 12/12/2026, passaram 76 casos diretos. A verificação adicional no processo isolado do Mac reproduziu a mesma resposta da função pura para os três arquivos da demonstração, para oito documentos de 100.000 caracteres cada e para oito arquivos com 8.200 linhas idênticas por fonte. O último caso devolveu zero diferenças. Os ensaios não medem acurácia em documentos reais ou adversários desconhecidos.

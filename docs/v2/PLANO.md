# V2 · Pesquisa em fontes abertas

O pedido é obter informações públicas por uma pergunta e conferir origens, versões e lacunas preservando a interface da V1. A unidade de entrega é um percurso real, da pergunta à resposta verificável, com retorno ao projeto após um reinício.

1. Preservar a revisão V1, fazer backup antes de alterações no banco e separar os ensaios do serviço ativo.
2. Consultar documentação de cada fonte e validar se permite consultas sem conta. Usar dados públicos agregados e temas impessoais. Nunca coletar segredos, investigar máquinas ou rastrear pessoas.
3. Criar prévia local com termos editáveis e consentimento por consulta. Implementar conectores de destinos fixos e leitura de artigo HTTPS informado com limites independentes do modelo.
4. Integrar o fluxo à fila e à memória do Moki. Identificar repetições, trechos ambíguos e informações datadas, distinguir recortes de manchetes, permitir anotação humana e ligar cada resposta às fontes.
5. Validar o modo nativo no Mac, testar estrutura separada em Docker Compose com dados próprios e impedir acesso à chave a partir da cópia.
6. Testar regressões, pesquisa real autorizada, cancelamento, retomada, acessibilidade e entrega limpa. Revalidar os hashes dos originais e do pacote.

A interface, o transporte de rede e os adaptadores de fontes são trabalhos paralelos, integrados pelo responsável pelo núcleo. O contrato inicial está em [web-v2](../architecture/web-v2.md). As conversas com OpenAI permanecem opcionais e fora da pesquisa automática. O limite anterior continua valendo. Nenhum serviço do HomeLab será acessado ou alterado.

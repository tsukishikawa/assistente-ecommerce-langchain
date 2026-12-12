# 🛒 Assistente de E-commerce com LangChain

[![Testes](https://github.com/tsukishikawa/assistente-ecommerce-langchain/actions/workflows/testes.yml/badge.svg)](https://github.com/tsukishikawa/assistente-ecommerce-langchain/actions/workflows/testes.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![LangChain](https://img.shields.io/badge/LangChain-1.x-1C3C3C)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-1C3C3C)
![Ollama](https://img.shields.io/badge/Ollama-local-000000)

Assistente de IA para a **Loja Aurora**, um e-commerce fictício de eletrônicos e itens para escritório.
O projeto foi construído em cinco etapas, e cada uma isola um conceito central de aplicações com LLMs:
**LCEL**, **memória**, **RAG**, **orquestração com grafos** e **agentes com ferramentas (tools)**.

Roda de graça no seu computador com o [Ollama](https://ollama.com) ou, trocando uma variável de ambiente,
com a API da OpenAI.

| Etapa | Conceito | Arquivo | Comando |
|---|---|---|---|
| 1 | Cadeias LCEL e saída estruturada | [`vitrine.py`](assistente/vitrine.py) | `python main.py vitrine AUR-003` |
| 2 | Memória de conversa | [`chat.py`](assistente/chat.py) | `python main.py chat` |
| 3 | RAG com citação das fontes | [`rag.py`](assistente/rag.py) | `python main.py rag "..."` |
| 4 | Orquestração com LangGraph (roteador) | [`roteador.py`](assistente/roteador.py) | `python main.py roteador "..."` |
| 5 | Agente com ferramentas | [`agente.py`](assistente/agente.py) | `python main.py agente "..."` |

## Sumário

- [Arquitetura](#arquitetura)
- [Conceitos](#conceitos)
  - [LangChain](#langchain)
  - [LCEL: compondo cadeias](#lcel-compondo-cadeias)
  - [RAG: respondendo com base em documentos](#rag-respondendo-com-base-em-documentos)
  - [Orquestração: cadeia, grafo e agente](#orquestração-cadeia-grafo-e-agente)
  - [Tools: dando ações ao modelo](#tools-dando-ações-ao-modelo)
  - [Memória](#memória)
  - [Prompts: regras com gatilho, fora do código](#prompts-regras-com-gatilho-fora-do-código)
- [O que aprendemos testando com um modelo local](#o-que-aprendemos-testando-com-um-modelo-local)
- [Como executar](#como-executar)
- [Testes](#testes)
- [Estrutura de pastas](#estrutura-de-pastas)
- [Limitações e próximos passos](#limitações-e-próximos-passos)

## Arquitetura

```mermaid
graph LR
    cli["main.py<br/>(CLI)"] --> etapas
    subgraph etapas["assistente/"]
        vitrine["1. vitrine<br/>cadeia LCEL"]
        chat["2. chat<br/>grafo + memória"]
        rag["3. rag<br/>retriever + cadeia"]
        roteador["4. roteador<br/>grafo condicional"]
        agente["5. agente<br/>laço com tools"]
    end
    config["config.py<br/>modelo de chat<br/>e de embeddings"] -.-> etapas
    catalogo[("catalogo.json<br/>12 produtos")] -.-> vitrine & chat & roteador & agente
    politicas[("politicas/*.md<br/>4 documentos")] -.-> rag
    prompts[("prompts/*.yaml<br/>personas e regras")] -.-> etapas
    rag -->|rota de suporte| roteador
    rag -->|tool consultar_politicas| agente
```

- **`config.py`** cria o modelo de chat e o de embeddings com `init_chat_model` e `init_embeddings`. O resto
  do código recebe um `BaseChatModel` e não sabe qual provedor está por trás, então trocar Ollama por OpenAI
  é só mudar `PROVEDOR_LLM` no `.env`.
- **`dados/`** guarda a "base de conhecimento" da loja: o catálogo (dados estruturados, com preço, estoque e
  peso), as políticas (texto livre em Markdown, sobre frete, trocas, garantia e pagamentos) e os
  **prompts** (personas e regras de comportamento em YAML, carregados por [`prompts.py`](assistente/prompts.py)).
- As etapas reaproveitam umas às outras: o roteador usa o RAG na rota de suporte, e o agente usa o mesmo
  RAG como ferramenta.

## Conceitos

### LangChain

O LangChain é uma biblioteca que padroniza as peças de uma aplicação com LLM (modelos, prompts, mensagens,
documentos, retrievers, ferramentas) atrás de interfaces comuns. Com isso dá para trocar o provedor, o
banco vetorial ou o modelo de embeddings sem reescrever a aplicação. Ele é dividido em pacotes:

| Pacote | Papel no projeto |
|---|---|
| `langchain-core` | As abstrações: `Runnable`, prompts, mensagens, `Document`, `InMemoryVectorStore`, `@tool` |
| `langchain` | Funções de alto nível: `init_chat_model`, `init_embeddings`, `create_agent` |
| `langchain-ollama`, `langchain-openai` | Integrações com cada provedor |
| `langchain-text-splitters` | Divisão de documentos em trechos para o RAG |
| `langgraph` | Orquestração com estado: grafos, rotas condicionais, checkpointers (memória) |

### LCEL: compondo cadeias

A **LangChain Expression Language** parte de uma ideia simples: quase tudo é um `Runnable`, um objeto com
`invoke`, `batch` e `stream`. Prompts, modelos e parsers são Runnables, e o operador `|` liga a saída de um
à entrada do próximo, como um pipe do terminal:

```python
cadeia_post = prompts.template("vitrine_post") | modelo | StrOutputParser()
#             dict -> mensagens                   -> AIMessage -> str
```

Na [vitrine](assistente/vitrine.py), três cadeias rodam em sequência. Cada uma depende da anterior: a
descrição usa a ficha, e o post usa a descrição. O `RunnablePassthrough.assign` executa uma cadeia e
**acrescenta** o resultado ao dicionário de entrada, então o estado vai se acumulando:

```python
return (
    RunnablePassthrough.assign(ficha=cadeia_ficha)          # {"produto"} -> {"produto", "ficha"}
    | RunnablePassthrough.assign(descricao=cadeia_descricao) # ... + "descricao"
    | RunnablePassthrough.assign(post=cadeia_post)           # ... + "post"
)
```

A **saída estruturada** (`modelo.with_structured_output(FichaProduto)`) faz o modelo preencher um esquema
Pydantic em vez de devolver texto livre. A ficha chega como objeto Python validado, com `titulo_seo`,
`publico_alvo`, `beneficios` e `palavras_chave`. Dependendo do provedor, isso é feito por tool calling (o
esquema vira uma "ferramenta" que o modelo é obrigado a chamar) ou restringindo o formato do JSON gerado,
como no Ollama.

### RAG: respondendo com base em documentos

O modelo não conhece as políticas da Loja Aurora e, se for perguntado, inventa uma resposta plausível. O
**RAG (Retrieval-Augmented Generation)** resolve isso sem treinar nada: a cada pergunta, buscamos os trechos
relevantes dos documentos e os colocamos no prompt, com a instrução de responder **só** com base neles.
Quando a política muda, basta editar o Markdown.

O [RAG do projeto](assistente/rag.py) tem duas fases:

```mermaid
graph LR
    subgraph indexacao["Indexação (uma vez, ao iniciar)"]
        md["politicas/*.md"] --> split["divide por seção ##<br/>e em trechos ≤ 800 caracteres"]
        split --> emb1["embeddings<br/>(bge-m3)"]
        emb1 --> store[("InMemoryVectorStore")]
    end
    subgraph consulta["Consulta (a cada pergunta)"]
        q["pergunta"] --> emb2["embedding<br/>da pergunta"]
        emb2 --> busca["3 trechos mais<br/>parecidos"]
        store --> busca
        busca --> prompt["prompt: responda só<br/>com este contexto"]
        prompt --> llm["LLM"] --> r["resposta + [fonte.md]"]
    end
```

- **Chunking.** O `MarkdownHeaderTextSplitter` divide cada documento pelas seções (`##`), assim um trecho não
  mistura assuntos. Seções longas passam pelo `RecursiveCharacterTextSplitter` (800 caracteres, com 100 de
  sobreposição para não cortar uma frase importante ao meio). Cada trecho guarda nos metadados o arquivo de
  origem, que depois é usado na citação.
- **Embeddings.** Um modelo de embeddings transforma texto em um vetor numérico, e textos com significado
  parecido geram vetores próximos. É isso que permite recuperar o trecho sobre a "Aurora+ Proteção (roubo,
  furto e danos acidentais)" para a pergunta "meu fone foi roubado, tenho cobertura?". Usamos o `bge-m3`
  (multilíngue, bom em português) no Ollama ou o `text-embedding-3-small` na OpenAI.
- **Vector store e retriever.** Os vetores ficam em um `InMemoryVectorStore`, e o retriever devolve os 3
  trechos mais similares à pergunta (`k=3`). Com só 4 documentos, a memória basta. Em produção, a troca por
  Chroma ou PGVector muda só a função `criar_retriever`.
- **Geração com citação.** A cadeia em LCEL recupera os trechos, formata o contexto e gera a resposta,
  devolvendo também os trechos usados:

```python
RunnablePassthrough.assign(trechos=itemgetter("pergunta") | retriever)
| RunnablePassthrough.assign(resposta=gerar_resposta)
```

**Onde o projeto *não* usa embeddings, e por quê:** o catálogo tem só 12 produtos, então o chat e a rota de
vendas colocam a lista inteira no prompt (o chamado *context stuffing*), e a ferramenta `buscar_produtos` faz
busca por texto. Para um catálogo grande, o caminho seria indexar os produtos com embeddings, como as
políticas.

### Orquestração: cadeia, grafo e agente

Orquestrar é decidir **em que ordem** os passos rodam e **quem decide** essa ordem. O projeto mostra os três
níveis, do mais previsível ao mais autônomo:

| | Cadeia (LCEL) | Grafo (LangGraph) | Agente |
|---|---|---|---|
| Exemplo no projeto | vitrine, RAG | roteador, chat | agente |
| Quem define o fluxo | O código, de forma fixa | O código define os caminhos possíveis, e um nó escolhe qual seguir | O modelo, a cada passo |
| Ramificação e laços | Não | Sim, explícitos | Sim, decididos pelo modelo |
| Previsibilidade | Alta | Alta | Menor |
| Bom para | Pipelines fixos | Fluxos com regras de negócio | Tarefas abertas, com várias consultas |

**Grafo com LangGraph.** No [roteador](assistente/roteador.py), o fluxo é um `StateGraph`: os **nós** são
funções que leem e atualizam um **estado** compartilhado (um `TypedDict` com `pergunta`, `destino`, `resposta`
e `fontes`), e as **arestas** dizem para onde ir depois. O nó `classificar` usa saída estruturada para
escolher a rota, e `add_conditional_edges` manda a execução para o nó correspondente:

```mermaid
graph TD
    inicio([início]) --> classificar
    classificar -.->|vendas| vendas["vendas<br/>consultor + catálogo no prompt"]
    classificar -.->|suporte| suporte["suporte<br/>cadeia de RAG"]
    classificar -.->|outro| outro["outro<br/>resposta fixa, sem LLM"]
    vendas --> fim([fim])
    suporte --> fim
    outro --> fim
```

Repare que a rota "outro" nem chama o modelo: rotear também serve para economizar chamadas e para não
deixar o LLM responder fora do escopo.

**Agente.** No [agente](assistente/agente.py), o `create_agent` monta um grafo com dois nós em laço, no
padrão conhecido como *ReAct* (raciocinar e agir):

```mermaid
graph LR
    inicio([pergunta]) --> model["model<br/>decide o próximo passo"]
    model -->|pediu ferramentas| tools["tools<br/>executa e devolve o resultado"]
    tools --> model
    model -->|respondeu| fim([resposta])
```

Para a pergunta *"Quanto fica o fone e a luminária com o AURORA50 para o CEP 01310-100? Posso devolver se não
gostar?"*, o modelo chama `montar_carrinho` e `consultar_politicas`, lê os resultados e só então escreve a
resposta. Nenhuma linha do código diz "chame essas duas"; a decisão é do modelo, guiada pelo prompt e pelas
descrições das ferramentas.

### Tools: dando ações ao modelo

Uma **tool** é uma função Python que o modelo pode pedir para executar. O modelo não roda código: ele devolve
uma mensagem dizendo *"chame `calcular_frete` com `cep='01310-100'` e `sku='AUR-004'`"*, o LangGraph executa a
função e devolve o resultado como uma `ToolMessage`. Esse mecanismo se chama **tool calling**.

Com o decorador `@tool`, o LangChain gera um esquema JSON a partir do **nome**, dos **tipos dos parâmetros** e
da **docstring**. É só isso que o modelo vê, então a docstring é, na prática, parte do prompt:

```python
@tool
def calcular_frete(cep: str, sku: str, quantidade: int = 1, cupom: str = "") -> dict:
    """Calcula o valor e o prazo do frete de um produto para um CEP.

    Args:
        cep: CEP de entrega, com ou sem traço (ex.: "01310-100").
        ...
    """
```

As [ferramentas do projeto](assistente/ferramentas.py):

| Ferramenta | O que faz |
|---|---|
| `buscar_produtos` | Busca no catálogo por termo, categoria e preço máximo (ignora acentos) |
| `consultar_estoque` | Mostra estoque e detalhes de um produto pelo SKU |
| `calcular_frete` | Calcula valor, prazo e frete grátis pela faixa de CEP e pelo peso |
| `aplicar_cupom` | Simula um cupom de desconto em um produto |
| `montar_carrinho` | Calcula um pedido com vários produtos: subtotal, cupom, frete pelo peso total e total a pagar, conferindo o estoque |
| `consultar_politicas` | Busca nas políticas os trechos que respondem a uma dúvida, usando o retriever do RAG |

Algumas decisões de projeto:

- **Os números vêm das ferramentas, não do modelo.** LLMs erram contas e inventam preços. O prompt proíbe o
  agente de calcular por conta própria, e as regras de frete e cupom ficam em Python, onde são testáveis.
- **Erros viram dados.** Uma ferramenta que falha devolve `{"erro": "SKU 'X' não encontrado. Use
  buscar_produtos..."}` em vez de lançar exceção, e o modelo usa a mensagem para se corrigir na próxima volta
  do laço.
- **Parâmetros estruturados.** O `montar_carrinho` recebe `itens: list[ItemCarrinho]`, um modelo Pydantic com
  `sku` e `quantidade`, e o LangChain transforma isso em um esquema JSON com lista de objetos.
- **RAG como ferramenta.** O `consultar_politicas` precisa do retriever, que só existe depois de gerar os
  embeddings. Por isso ele é criado por uma *factory* (`criar_consultar_politicas(retriever)`), uma função que
  monta a tool por meio de uma *closure*. Assim o mesmo RAG da etapa 3 serve ao roteador e ao agente.

### Memória

O LLM não guarda estado entre chamadas: a "memória" é reenviar o histórico a cada mensagem. No
[chat](assistente/chat.py), o histórico fica em um **checkpointer** do LangGraph (`InMemorySaver`), separado
por `thread_id`. Duas conversas com `thread_id` diferentes não se misturam. Antes de chamar o modelo, o
`trim_messages` mantém só as 20 mensagens mais recentes, para conversas longas não estourarem a janela de
contexto. Para ver uma conversa de exemplo, rode `python main.py chat --demo`.

### Prompts: regras com gatilho, fora do código

Os prompts mudam muito mais do que o código: um ajuste de tom, uma regra nova depois de um erro do modelo, um
exemplo para um caso ambíguo. Por isso eles ficam em [`dados/prompts/`](dados/prompts/LEIAME.md), em YAML, e
não em strings espalhadas pelos módulos:

| Arquivo | Conteúdo |
|---|---|
| `loja.yaml` | Nome e segmento da loja, disponíveis em todo prompt como `{loja}` e `{segmento}` |
| `regras.yaml` | Regras de comportamento, cada uma com gatilho, ação e onde vale |
| `assistentes/<id>.yaml` | Persona e template de cada assistente (agente, chat, roteador, vendas, suporte, vitrine) |

Cada regra separa **quando** agir de **o que** fazer, e diz em quais assistentes entra:

```yaml
- id: consultar-politicas
  quando: o cliente perguntar sobre trocas, devoluções, garantia, formas de pagamento, entrega ou atendimento
  faca: chame consultar_politicas, use só o que a ferramenta devolver e cite o arquivo entre colchetes.
  nunca: responda sobre essas regras de memória.
  exemplos:
    - cliente: Quanto fica o mouse para o CEP 01310-100? Posso devolver se não gostar?
      acao: calcular_frete e consultar_politicas
  aplica_em: [agente]
  ferramentas: [consultar_politicas]
```

No prompt, ela vira `7. Quando o cliente perguntar sobre trocas, ...: chame consultar_politicas, ... Nunca
responda sobre essas regras de memória. Exemplo: "..." -> calcular_frete e consultar_politicas.` São duas
decisões diferentes:

- **Se a regra entra no prompt** é decidido pelo código, antes de chamar o modelo, com `aplica_em`, `ativa` e
  `ferramentas`. A regra acima só aparece quando o agente recebe a ferramenta `consultar_politicas`, ou seja,
  quando foi criado com o retriever do RAG.
- **Quando o modelo deve aplicá-la** está no `quando`. Com `sempre`, a regra vale em toda resposta.

O [`prompts.py`](assistente/prompts.py) valida tudo ao carregar, com mensagens que apontam o arquivo e o
campo: erro de digitação num campo, `id` repetido, regra para um assistente que não existe, regra que depende
de uma ferramenta que o assistente nunca recebe, variável desconhecida no template (`{lojaa}`) ou variável
obrigatória esquecida (`{pergunta}`). Assim, um prompt quebrado não chega ao meio de uma conversa. Para
conferir e inspecionar:

```bash
python main.py prompts            # valida e lista assistentes e regras, com os gatilhos
python main.py prompts agente     # mostra o prompt final que o modelo recebe
```

## O que aprendemos testando com um modelo local

Os testes com o `qwen3:8b` (8 bilhões de parâmetros, rodando no Ollama) mostraram limitações típicas de
modelos pequenos em agentes, e como contorná-las:

| Problema observado | Solução adotada |
|---|---|
| Ao montar um carrinho, o modelo **inventava SKUs** (pedia "fone" e recebia o mouse) | O prompt do agente traz a lista `SKU: nome` dos 12 produtos, sem preços. Preço e estoque continuam vindo só das ferramentas |
| Em perguntas mistas ("quanto fica? posso devolver?"), o modelo **respondia a política de memória**, inventando prazos | Regra explícita no prompt com um exemplo de pergunta mista e uma checagem final: "cada pergunta teve sua ferramenta?" |
| O classificador do roteador ignorava as descrições do esquema | As regras e exemplos foram para o prompt, porque no Ollama a saída estruturada só restringe o formato do JSON |
| A atendente respondia "posso sugerir alguns produtos" em vez de citar o produto que resolvia o problema | A regra `sugerir-produtos` pede o produto pelo nome e proíbe a ajuda genérica (`nunca`). A atendente passou a sugerir o Hub USB-C em 3 de 3 conversas de teste, contra 1 de 2 antes |

Mesmo assim, o modelo pequeno às vezes pula a segunda parte de uma pergunta mista. Modelos maiores (ou o
modo de raciocínio, desligado em [`config.py`](assistente/config.py) por velocidade) seguem as regras com
mais consistência.

## Como executar

Requisito: Python 3.12 ou superior.

```bash
git clone https://github.com/tsukishikawa/assistente-ecommerce-langchain.git
cd assistente-ecommerce-langchain

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
```

**Opção A: Ollama (grátis, local, padrão).** Instale o [Ollama](https://ollama.com/download) e baixe os
modelos (uns 6,5 GB no total):

```bash
ollama pull qwen3:8b    # modelo de chat, com suporte a tool calling
ollama pull bge-m3      # embeddings multilíngues, usados no RAG
```

Com o Ollama aberto, não precisa configurar mais nada. Os modelos de 8B rodam bem com 16 GB de memória. Em
máquinas mais modestas, use `MODELO_CHAT="qwen3:4b"` no `.env`.

**Opção B: OpenAI (paga por uso).** No `.env`, defina `PROVEDOR_LLM="openai"` e preencha `OPENAI_API_KEY`.
Os modelos padrão são `gpt-4.1-mini` e `text-embedding-3-small`.

**Rodando.** Cada comando já tem uma pergunta de exemplo, então todos funcionam sem argumentos:

```bash
python main.py --help                 # lista os comandos
python main.py vitrine AUR-003        # ficha, descrição e post de um produto
python main.py chat --demo            # conversa de exemplo com memória
python main.py rag "Meu fone foi roubado, tenho cobertura?"
python main.py roteador "Trabalho em casa e minhas costas doem, o que vocês recomendam?"
python main.py agente "Quero o fone bluetooth e a luminária de mesa com o cupom AURORA50 para o CEP 01310-100. Quanto fica? Posso devolver se não gostar?"
python main.py --debug rag            # mostra cada passo das cadeias
python main.py prompts agente         # mostra o prompt final do agente (não precisa de modelo)
```

O agente lista as ferramentas que chamou antes da resposta, por exemplo
`🔧 montar_carrinho(itens=[...], cep='01310-100', cupom='AURORA50')`. Se faltar alguma coisa (Ollama
desligado, modelo não baixado, chave ausente), o programa avisa o que fazer.

### Painel web

```bash
python servidor.py              # abra http://localhost:8000
```

Um painel de atendimento com cara de macOS, em rosa e roxo, que se adapta do monitor ao celular (no iPhone
vira app em tela cheia, com o dock embaixo). O dock abre quatro apps:

- **Chats.** Conversas no estilo do WhatsApp, respondidas pelo agente da etapa 5, com memória por conversa e
  as ferramentas usadas embaixo de cada resposta. Dá para escrever como cliente (para testar a IA) ou como
  atendente, assumir uma conversa e devolvê-la à IA. Ao clicar no cliente, um painel mostra o cadastro e o
  que ele contou na conversa (nome, CEP, e-mail, telefone, cupom, produtos), lido das mensagens.
- **Funil de vendas.** Indicadores, conversão por etapa e um quadro com os clientes: arraste um cartão para
  mudar de etapa. A etapa também avança sozinha quando o cliente cita um produto, um CEP ou quer pagar.
- **Atendimento.** A equipe humana: status, carga, resolvidos, tempo de primeira resposta, CSAT e vendas,
  a fila de quem pediu um humano e o detalhe de cada atendente.
- **Lia.** Uma conversa direta com o agente, para a equipe tirar dúvidas e testar respostas, com sugestões
  de perguntas e as ferramentas usadas em cada resposta.

O front é HTML, CSS e JavaScript puros em [`web/`](web/), sem build. O [`servidor.py`](servidor.py) usa só
a biblioteca padrão e expõe `GET /api/status` e `POST /api/chat`. Sem o servidor (abrindo o
`web/index.html` direto) ou sem o modelo, o painel entra em modo demonstração, com respostas simples. As
conversas e o funil ficam salvos no navegador. O botão ↻ na barra de menu restaura os dados de exemplo.
As métricas da equipe humana são fictícias.

#### Publicando: painel no GitHub Pages, agente no Render

O GitHub Pages só hospeda arquivos estáticos, então o painel fica lá e o `servidor.py` roda no
[Render](https://render.com) (plano gratuito), usando a OpenAI. O Ollama não roda em hospedagem gratuita.

1. **Backend.** No Render, crie um *Blueprint* a partir deste repositório: ele lê o
   [`render.yaml`](render.yaml) e pede a `OPENAI_API_KEY` e um `CODIGO_ACESSO`, à sua escolha. Anote o
   endereço do serviço, por exemplo `https://aurora-painel-api.onrender.com`.
2. **Painel.** Em *Settings > Pages*, escolha *GitHub Actions* como fonte. Em *Settings > Secrets and
   variables > Actions > Variables*, crie `API_URL` com o endereço do passo 1. O workflow
   [`pages.yml`](.github/workflows/pages.yml) publica a pasta `web/` a cada push na branch padrão.
3. **Uso.** O painel pede o código de acesso uma vez e o guarda no navegador. Sem o código, funciona em
   modo demonstração.

O servidor se protege com as variáveis de ambiente abaixo. Assim, quem não tem o código não gasta a sua
chave, e mesmo quem tem não passa dos limites:

| Variável | Para que serve | Padrão |
|---|---|---|
| `CODIGO_ACESSO` | código exigido em `/api/chat` | vazio (sem código, uso local) |
| `ORIGENS_PERMITIDAS` | sites que podem chamar a API (CORS), separados por vírgula | nenhum |
| `LIMITE_POR_MINUTO` | mensagens por minuto de cada IP | 10 |
| `LIMITE_POR_DIA` | mensagens por dia, somando todo mundo | 300 |

No plano gratuito, o Render desliga o servidor depois de 15 minutos sem uso. A primeira mensagem depois
disso leva até um minuto, e o painel mostra "Acordando o servidor…" enquanto isso.

## Testes

```bash
pytest
```

Os testes não chamam nenhum modelo de verdade. Eles usam:

- um **modelo falso** ([`tests/falsos.py`](tests/falsos.py)) que devolve respostas pré-definidas, inclusive
  chamadas de ferramentas, para verificar o fluxo das cadeias, as rotas do grafo e o laço do agente;
- o `DeterministicFakeEmbedding`, que gera vetores sem chamar um modelo de embeddings, para testar o RAG;
- testes diretos das ferramentas, com valores de frete e desconto conferidos à mão contra as políticas.

Assim os testes rodam em cerca de 1 segundo e sem custo, também no GitHub Actions a cada push.

## Estrutura de pastas

```
├── main.py                  # linha de comando
├── servidor.py              # servidor do painel web (API do chat + arquivos de web/)
├── web/                     # painel: index.html, estilos.css e js/ (chats, funil, atendimento)
├── assistente/
│   ├── config.py            # provedor (Ollama/OpenAI), modelo, embeddings e caminhos
│   ├── prompts.py           # carrega e valida dados/prompts/
│   ├── catalogo.py          # leitura do catálogo
│   ├── vitrine.py           # 1. cadeias LCEL e saída estruturada
│   ├── chat.py              # 2. memória
│   ├── rag.py               # 3. RAG
│   ├── roteador.py          # 4. grafo com LangGraph
│   ├── ferramentas.py       # tools do agente
│   └── agente.py            # 5. agente
├── dados/
│   ├── catalogo.json        # 12 produtos
│   ├── politicas/*.md       # frete, trocas, garantia, pagamentos
│   └── prompts/             # loja.yaml, regras.yaml e assistentes/*.yaml (veja o LEIAME.md)
└── tests/
```

## Limitações e próximos passos

- **Etapas independentes.** Cada etapa é um comando separado. Um assistente único juntaria tudo: o roteador
  mandando vendas para o agente e suporte para o RAG, com memória na conversa toda.
- **Índice recriado a cada execução.** O `InMemoryVectorStore` não persiste, então os embeddings das
  políticas são recalculados toda vez. Um banco vetorial persistente (Chroma, PGVector) evitaria isso.
- **Busca de produtos por texto.** O `buscar_produtos` procura o termo exato, então "barulho" não encontra o
  Fone Bluetooth Pulse ANC, descrito com "cancelamento ativo de ruído". Indexar o catálogo com embeddings
  resolveria.
- **Sem avaliação sistemática.** Os testes verificam o fluxo e a validade dos prompts, não a qualidade das
  respostas do modelo. Um conjunto de perguntas com as ferramentas e respostas esperadas, rodado a cada
  mudança em `dados/prompts/`, mediria se uma regra nova melhorou ou piorou o assistente.

## Créditos

Inspirado no curso [LangChain e Python: criando ferramentas com a LLM OpenAI](https://github.com/alura-cursos/4741-LangChain-e-Python-criando-ferramentas-com-a-LLM-OpenAI),
da Alura. O tema é outro, e o código foi atualizado para o LangChain 1.x e o LangGraph 1.x (por exemplo,
checkpointer no lugar do `RunnableWithMessageHistory`, descontinuado, e `InMemoryVectorStore` no lugar do FAISS
do `langchain-community`), além de ganhar o agente com ferramentas, o suporte ao Ollama e os testes
automatizados.

## Licença

[MIT](LICENSE). A Loja Aurora, seus produtos e políticas são fictícios.

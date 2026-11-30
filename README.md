# 🛒 Assistente de E-commerce com LangChain

[![Testes](https://github.com/tsukishikawa/assistente-ecommerce-langchain/actions/workflows/testes.yml/badge.svg)](https://github.com/tsukishikawa/assistente-ecommerce-langchain/actions/workflows/testes.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![LangChain](https://img.shields.io/badge/LangChain-1.x-1C3C3C)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-1C3C3C)

Assistente de IA para a **Loja Aurora**, uma loja online fictícia de eletrônicos e itens para escritório.
O projeto passa, em cinco etapas, pelos principais recursos do LangChain e do LangGraph: cadeias,
saída estruturada, memória, RAG, roteamento e agentes com ferramentas.

> Inspirado no curso [LangChain e Python: criando ferramentas com a LLM OpenAI](https://github.com/alura-cursos/4741-LangChain-e-Python-criando-ferramentas-com-a-LLM-OpenAI),
> da Alura. Aqui o tema é outro, o código foi atualizado para o LangChain 1.x e o projeto ganhou um agente
> com ferramentas e testes automatizados.

## O que o projeto faz

| Etapa | Conceito | Arquivo | Comando |
|---|---|---|---|
| 1 | Cadeias LCEL e saída estruturada com Pydantic | [`assistente/vitrine.py`](assistente/vitrine.py) | `python main.py vitrine AUR-003` |
| 2 | Chat com memória por sessão | [`assistente/chat.py`](assistente/chat.py) | `python main.py chat` |
| 3 | RAG com citação das fontes | [`assistente/rag.py`](assistente/rag.py) | `python main.py rag "..."` |
| 4 | Roteamento com LangGraph | [`assistente/roteador.py`](assistente/roteador.py) | `python main.py roteador "..."` |
| 5 | Agente com ferramentas | [`assistente/agente.py`](assistente/agente.py) | `python main.py agente "..."` |

Os dados da loja estão em [`dados/`](dados): um [catálogo](dados/catalogo.json) com 12 produtos e quatro
[políticas](dados/politicas) (frete, trocas, garantia, pagamentos e cupons). As políticas alimentam o RAG,
e as ferramentas do agente seguem as mesmas regras de frete e cupons.

### 1. Vitrine: cadeias e saída estruturada

A partir de um produto do catálogo, três cadeias rodam em sequência para gerar o conteúdo da página:

1. uma **ficha de marketing** estruturada (`FichaProduto`: título SEO, público-alvo, benefícios e palavras-chave),
   usando `with_structured_output`;
2. a **descrição** da página do produto, escrita a partir da ficha;
3. um **post para Instagram**, escrito a partir da descrição.

```python
return (
    RunnablePassthrough.assign(ficha=cadeia_ficha)
    | RunnablePassthrough.assign(descricao=cadeia_descricao)
    | RunnablePassthrough.assign(post=cadeia_post)
)
```

### 2. Chat com memória

A Lia, atendente virtual, lembra o que foi dito na conversa. O histórico é salvo por um checkpointer do
LangGraph (`InMemorySaver`), separado por `thread_id`, e o `trim_messages` envia ao modelo só as 20 mensagens
mais recentes. Use `python main.py chat --demo` para ver uma conversa de exemplo.

### 3. RAG nas políticas da loja

As políticas em Markdown são divididas por seção (`MarkdownHeaderTextSplitter`), indexadas com embeddings da
OpenAI em um `InMemoryVectorStore` e consultadas a cada pergunta. O modelo responde **só** com base nos trechos
recuperados e indica o arquivo de origem.

```bash
python main.py rag "Comprei um fone e ele foi roubado. Tenho cobertura?"
```

### 4. Roteador com LangGraph

Um classificador com saída estruturada decide o caminho da mensagem. A rota de suporte reaproveita a cadeia
de RAG da etapa 3, e a rota "outro" responde sem chamar o modelo.

```mermaid
graph TD
    inicio([início]) --> classificar
    classificar -.->|vendas| vendas["vendas<br/>consultor Theo + catálogo"]
    classificar -.->|suporte| suporte["suporte<br/>RAG nas políticas"]
    classificar -.->|outro| outro["outro<br/>resposta padrão"]
    vendas --> fim([fim])
    suporte --> fim
    outro --> fim
```

### 5. Agente com ferramentas

Com o `create_agent`, o modelo decide sozinho quais ferramentas chamar e em que ordem, e usa os resultados
para responder. Assim ele consulta preços, estoque e frete de verdade em vez de inventar valores.

| Ferramenta | O que faz |
|---|---|
| `buscar_produtos` | Busca no catálogo por termo, categoria e preço máximo (ignora acentos) |
| `consultar_estoque` | Mostra estoque e detalhes de um produto pelo SKU |
| `calcular_frete` | Calcula valor, prazo e frete grátis pela faixa de CEP e pelo peso |
| `aplicar_cupom` | Simula um cupom de desconto e devolve o valor final |

```bash
python main.py agente "Quero um mouse sem fio até R$ 200. Quanto fica com o cupom PERIFERICOS15 e qual o frete para o CEP 01310-100?"
```

A saída lista as ferramentas usadas (por exemplo, `🔧 calcular_frete(cep='01310-100', sku='AUR-004')`) antes da resposta.

## Como executar

Requisitos: Python 3.12 ou superior e uma [chave de API da OpenAI](https://platform.openai.com/api-keys).

```bash
# 1. Clone o repositório
git clone https://github.com/tsukishikawa/assistente-ecommerce-langchain.git
cd assistente-ecommerce-langchain

# 2. Crie e ative um ambiente virtual
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Configure a chave da OpenAI
cp .env.example .env             # depois edite o .env com a sua chave
```

Depois é só rodar qualquer etapa (`python main.py --help` lista todas). Cada comando já tem uma pergunta de
exemplo, então `python main.py rag` funciona mesmo sem argumentos. Para ver cada passo das cadeias, use
`python main.py --debug <comando>`.

O modelo padrão é o `gpt-4.1-mini`. Para usar outro, defina `OPENAI_MODEL` no `.env`.

## Testes

```bash
pytest
```

Os testes não chamam a API da OpenAI. Eles usam um modelo falso ([`tests/falsos.py`](tests/falsos.py)) que
devolve respostas pré-definidas, inclusive chamadas de ferramentas. Com ele é possível verificar o fluxo das
cadeias, a memória entre sessões, o RAG, as rotas do grafo e o laço do agente, sem custo. Os testes rodam a
cada push no GitHub Actions.

## Estrutura

```
├── main.py                  # linha de comando
├── assistente/
│   ├── config.py            # modelo, embeddings e caminhos
│   ├── catalogo.py          # leitura do catálogo
│   ├── vitrine.py           # 1. cadeias e saída estruturada
│   ├── chat.py              # 2. memória
│   ├── rag.py               # 3. RAG
│   ├── roteador.py          # 4. LangGraph
│   ├── ferramentas.py       # ferramentas do agente
│   └── agente.py            # 5. agente
├── dados/
│   ├── catalogo.json
│   └── politicas/*.md
└── tests/
```

## O que muda em relação ao curso

| No curso | Neste projeto |
|---|---|
| LangChain 0.3 | LangChain 1.x e LangGraph 1.x |
| `JsonOutputParser` com instruções de formato no prompt | `with_structured_output` com modelos Pydantic |
| Memória com `RunnableWithMessageHistory` | Checkpointer do LangGraph, já que o `RunnableWithMessageHistory` foi descontinuado no langchain-core 1.3.3 |
| FAISS via `langchain-community` | `InMemoryVectorStore` do `langchain-core`, porque o `langchain-community` está sendo descontinuado |
| RAG com divisão por tamanho | Divisão por seções do Markdown e citação das fontes |
| Roteador com duas rotas independentes | Três rotas, e a de suporte reaproveita o RAG |
| — | Agente com quatro ferramentas (`create_agent`) |
| — | Testes automatizados com modelo falso e GitHub Actions |

## Licença

[MIT](LICENSE). A Loja Aurora, seus produtos e políticas são fictícios.

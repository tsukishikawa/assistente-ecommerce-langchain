# Prompts da loja

Tudo o que os assistentes "sabem" sobre como se comportar está nesta pasta. Para mudar um prompt, edite os
arquivos daqui. O código Python não precisa ser alterado.

```
dados/prompts/
├── loja.yaml               nome e segmento da loja ({loja} e {segmento} em qualquer prompt)
├── regras.yaml             regras de comportamento, cada uma com o seu gatilho
└── assistentes/            um arquivo por assistente: persona e template
    ├── agente.yaml             python main.py agente
    ├── chat.yaml               python main.py chat
    ├── roteador.yaml           python main.py roteador (triagem + resposta fora do escopo)
    ├── vendas.yaml             rota "vendas" do roteador
    ├── suporte.yaml            python main.py rag e rota "suporte" do roteador
    └── vitrine_*.yaml          python main.py vitrine (ficha, descrição e post)
```

## Fluxo de edição

```bash
# 1. edite o YAML
python main.py prompts            # 2. valida tudo e lista as regras com seus gatilhos
python main.py prompts agente     # 3. mostra o prompt final que o modelo vai receber
python main.py agente "..."       # 4. teste com o modelo
pytest                            # 5. confere se nada quebrou
```

Os prompts são lidos quando o programa começa. Um chat ou servidor que já estava aberto só vê a mudança depois
de reiniciado.

## Anatomia de uma regra

```yaml
- id: frete-produto-unico                  # nome único (minúsculas, números e hífens)
  quando: o pedido tiver um único produto e o cliente informar um CEP   # GATILHO
  faca: chame calcular_frete (passe também o cupom, se houver).         # AÇÃO
  nunca: estime o frete por conta própria. # opcional: proibição explícita
  exemplos:                                # opcional: mostra o gatilho na prática
    - cliente: Quanto fica o mouse para o CEP 01310-100?
      acao: calcular_frete
  aplica_em: [agente]                      # em quais assistentes ela entra
  ferramentas: [calcular_frete]            # opcional: só entra se o assistente tiver esta ferramenta
  ativa: true                              # opcional: false desliga sem apagar
```

No prompt, ela vira uma linha numerada:

```
6. Quando o pedido tiver um único produto e o cliente informar um CEP: chame calcular_frete (passe também
   o cupom, se houver). Nunca estime o frete por conta própria. Exemplo: "Quanto fica o mouse para o CEP
   01310-100?" -> calcular_frete.
```

### As duas perguntas de "quando"

| Pergunta | Quem decide | Campos |
|---|---|---|
| **A regra entra neste prompt?** | O código, antes de chamar o modelo | `aplica_em`, `ferramentas`, `ativa` |
| **O modelo deve aplicá-la agora?** | O modelo, lendo a mensagem do cliente | `quando` (e `exemplos`) |

- Uma regra entra no prompt de um assistente se ele estiver em `aplica_em`, se ela estiver `ativa` e se o
  assistente tiver **todas** as `ferramentas` listadas. Exemplo: `consultar-politicas` só aparece no agente
  quando ele recebe o retriever do RAG. Sem a ferramenta, a regra sai e o modelo não fica tentando chamar
  algo que não existe.
- Já dentro do prompt, o `quando` diz ao modelo em que situação agir. Use `sempre` para regras que valem em
  toda resposta, que aparecem sem o "Quando ...:".

### Boas práticas para escrever regras

- **Um gatilho por regra.** Se a frase tem "se A, faça X; se B, faça Y", separe em duas regras.
- **Gatilho observável.** Descreva algo que está na mensagem ("o cliente informar um CEP"), e não uma
  intenção vaga ("o cliente estiver interessado").
- **Ação concreta.** Diga qual ferramenta chamar ou o que escrever, de preferência com o nome exato.
- **Use `nunca` para o erro que você já viu acontecer.** Proibições explícitas funcionam melhor do que
  esperar que o modelo deduza.
- **Exemplos para casos ambíguos.** Um par pergunta -> ação ajuda muito modelos pequenos como o `qwen3:8b`.
- **A ordem importa.** As regras aparecem na ordem do arquivo. Checagens finais, como
  `conferir-antes-de-responder`, ficam por último.

## Variáveis dos templates

Cada assistente tem variáveis que vêm dos arquivos e outras que o código preenche a cada chamada. O cabeçalho
de cada YAML lista as dele, e `python main.py prompts <assistente>` também mostra.

| Variável | De onde vem |
|---|---|
| `{loja}`, `{segmento}` | `loja.yaml` |
| `{regras}` | `regras.yaml`, já filtradas e numeradas |
| `{rotas}`, `{exemplos_rotas}` | campo `rotas:` do `roteador.yaml` |
| `{pergunta}`, `{catalogo}`, `{produtos}`, `{contexto}`... | o código, a cada chamada |

Para escrever uma chave literal no texto (por exemplo, um JSON), use `{{` e `}}`.

## O que a validação pega

Ao carregar, qualquer um destes problemas interrompe o programa com uma mensagem que aponta o arquivo e o campo:

- YAML mal formado ou campo com erro de digitação (`quado` no lugar de `quando`);
- `id` repetido ou `aplica_em` com um assistente que não existe;
- regra que depende de uma ferramenta que o assistente nunca recebe;
- template com variável desconhecida (`{lojaa}`), sem uma variável obrigatória (`{pergunta}`) ou sem
  `{regras}` quando há regras apontando para ele;
- rotas do roteador diferentes de `vendas`, `suporte` e `outro`, que são os nós do grafo.

## O que não fica aqui

- **Descrição das ferramentas.** A docstring de cada tool em `assistente/ferramentas.py` é o que o modelo lê
  sobre ela. Ela fica junto da função porque descreve os parâmetros da assinatura.
- **Campos da saída estruturada.** `FichaProduto` (vitrine) e `Rota` (roteador) são classes Pydantic no código.

## Testando uma versão alternativa

Copie esta pasta, edite a cópia e aponte a variável `PASTA_PROMPTS` para ela:

```bash
cp -r dados/prompts /tmp/prompts-v2
PASTA_PROMPTS=/tmp/prompts-v2 python main.py agente "..."
```

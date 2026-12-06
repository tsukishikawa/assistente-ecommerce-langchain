"""Linha de comando do assistente de e-commerce da Loja Aurora.

Usa o Ollama (grátis, local) por padrão; para usar a OpenAI, defina PROVEDOR_LLM=openai no .env.

Exemplos:
    python main.py vitrine AUR-003
    python main.py chat
    python main.py rag "Meu fone foi roubado, tenho cobertura?"
    python main.py roteador "Quero um presente para quem trabalha em home office"
    python main.py agente "Quanto fica o mouse sem fio com frete para o CEP 01310-100?"
    python main.py prompts          # valida dados/prompts/ e lista assistentes e regras
    python main.py prompts agente   # mostra o prompt final de um assistente
"""

import argparse
import sys
import uuid

from assistente import config

EXEMPLO_RAG = "Comprei um fone e ele foi roubado. Tenho cobertura? O que preciso fazer?"
EXEMPLO_ROTEADOR = "Trabalho em home office e sinto dor nas costas. O que vocês recomendam?"
EXEMPLO_AGENTE = (
    "Quero um mouse sem fio até R$ 200. Tem em estoque? Quanto fica com o cupom PERIFERICOS15 "
    "e qual o frete para o CEP 01310-100?"
)
PERGUNTAS_DEMO_CHAT = [
    "Oi! Estou montando um setup para trabalhar de casa.",
    "Já tenho monitor, mas meu notebook tem só uma porta USB-C. Isso é um problema?",
    "Pode me lembrar qual era o meu objetivo no começo da conversa?",
]


def executar_vitrine(args: argparse.Namespace) -> None:
    from assistente.vitrine import gerar_conteudo

    resultado = gerar_conteudo(args.sku, config.criar_modelo(temperatura=0.7))
    ficha = resultado["ficha"]
    print(f"# {ficha.titulo_seo}\n")
    print(f"Público-alvo: {ficha.publico_alvo}")
    print("Benefícios:")
    for beneficio in ficha.beneficios:
        print(f"  - {beneficio}")
    print(f"Palavras-chave: {', '.join(ficha.palavras_chave)}\n")
    print(f"## Descrição\n{resultado['descricao']}\n")
    print(f"## Post\n{resultado['post']}")


def executar_chat(args: argparse.Namespace) -> None:
    from assistente.chat import conversar, criar_chat

    chat = criar_chat(config.criar_modelo())
    sessao = str(uuid.uuid4())

    if args.demo:
        for pergunta in PERGUNTAS_DEMO_CHAT:
            print(f"Você: {pergunta}")
            print(f"Lia: {conversar(chat, pergunta, sessao)}\n")
        return

    print("Converse com a Lia, atendente da Loja Aurora. Digite 'sair' para encerrar.\n")
    while True:
        try:
            mensagem = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if mensagem.lower() in {"sair", "exit", "quit"}:
            break
        if mensagem:
            print(f"Lia: {conversar(chat, mensagem, sessao)}\n")


def executar_rag(args: argparse.Namespace) -> None:
    from assistente.rag import criar_cadeia_rag, criar_retriever, fontes_dos_trechos

    retriever = criar_retriever(config.criar_embeddings())
    cadeia = criar_cadeia_rag(config.criar_modelo(temperatura=0), retriever)
    resultado = cadeia.invoke({"pergunta": args.pergunta})
    print(f"Pergunta: {args.pergunta}\n")
    print(resultado["resposta"])
    print(f"\nTrechos consultados: {', '.join(fontes_dos_trechos(resultado['trechos']))}")


def executar_roteador(args: argparse.Namespace) -> None:
    from assistente.rag import criar_retriever
    from assistente.roteador import criar_roteador

    roteador = criar_roteador(config.criar_modelo(temperatura=0), criar_retriever(config.criar_embeddings()))
    resultado = roteador.invoke({"pergunta": args.pergunta})
    print(f"Pergunta: {args.pergunta}")
    print(f"Rota escolhida: {resultado['destino']}\n")
    print(resultado["resposta"])
    if resultado.get("fontes"):
        print(f"\nFontes: {', '.join(resultado['fontes'])}")


def executar_agente(args: argparse.Namespace) -> None:
    from assistente.agente import criar_agente, perguntar_ao_agente
    from assistente.rag import criar_retriever

    agente = criar_agente(config.criar_modelo(temperatura=0), retriever=criar_retriever(config.criar_embeddings()))
    resposta, chamadas = perguntar_ao_agente(agente, args.pergunta)
    print(f"Pergunta: {args.pergunta}\n")
    if chamadas:
        print("Ferramentas usadas:")
        for chamada in chamadas:
            print(f"  🔧 {chamada}")
        print()
    print(resposta)


def executar_prompts(args: argparse.Namespace) -> None:
    from assistente.prompts import carregar_prompts, descrever

    print(descrever(carregar_prompts(), args.assistente))


def criar_parser() -> argparse.ArgumentParser:
    from assistente.prompts import CONTRATOS

    parser = argparse.ArgumentParser(description="Assistente de e-commerce da Loja Aurora com LangChain.")
    parser.add_argument("--debug", action="store_true", help="mostra cada passo das cadeias (set_debug)")
    comandos = parser.add_subparsers(dest="comando", required=True)

    vitrine = comandos.add_parser("vitrine", help="1. cadeias: gera ficha, descrição e post de um produto")
    vitrine.add_argument("sku", nargs="?", default="AUR-001", help="SKU do produto (padrão: AUR-001)")
    vitrine.set_defaults(funcao=executar_vitrine)

    chat = comandos.add_parser("chat", help="2. memória: conversa com a atendente virtual")
    chat.add_argument("--demo", action="store_true", help="roda uma conversa de exemplo em vez do modo interativo")
    chat.set_defaults(funcao=executar_chat)

    rag = comandos.add_parser("rag", help="3. RAG: responde com base nas políticas da loja")
    rag.add_argument("pergunta", nargs="?", default=EXEMPLO_RAG)
    rag.set_defaults(funcao=executar_rag)

    roteador = comandos.add_parser("roteador", help="4. LangGraph: direciona para vendas, suporte ou outro")
    roteador.add_argument("pergunta", nargs="?", default=EXEMPLO_ROTEADOR)
    roteador.set_defaults(funcao=executar_roteador)

    agente = comandos.add_parser(
        "agente", help="5. agente: usa ferramentas de catálogo, carrinho, frete, cupom e políticas"
    )
    agente.add_argument("pergunta", nargs="?", default=EXEMPLO_AGENTE)
    agente.set_defaults(funcao=executar_agente)

    prompts = comandos.add_parser("prompts", help="valida os prompts de dados/prompts/ e mostra as regras de cada um")
    prompts.add_argument("assistente", nargs="?", choices=list(CONTRATOS), help="mostra o prompt final deste assistente")
    # Só lê arquivos: não precisa do Ollama nem da chave da OpenAI.
    prompts.set_defaults(funcao=executar_prompts, precisa_modelo=False)

    return parser


def main() -> None:
    from assistente.prompts import ErroPrompts

    args = criar_parser().parse_args()
    if getattr(args, "precisa_modelo", True):
        erro = config.verificar_configuracao()
        if erro:
            sys.exit(erro)
    if args.debug:
        from langchain_core.globals import set_debug

        set_debug(True)
    try:
        args.funcao(args)
    except ErroPrompts as erro:
        sys.exit(str(erro))


if __name__ == "__main__":
    main()

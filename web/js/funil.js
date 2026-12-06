/* App Funil de vendas: indicadores, funil por etapa e quadro com os clientes (arraste para mudar de etapa). */
"use strict";

const estadoFunil = { etapaMovel: "interessado", destaque: null };

function resumoFunil() {
  const clientes = estado.clientes;
  const vendas = clientes.filter((c) => c.etapa === "venda");
  const abertos = clientes.filter((c) => c.etapa !== "venda");
  const valorVendas = vendas.reduce((s, c) => s + valorInteresse(c), 0);
  return {
    total: clientes.length,
    emNegociacao: abertos.reduce((s, c) => s + valorInteresse(c), 0),
    abertos: abertos.length,
    vendas: vendas.length,
    valorVendas,
    conversao: clientes.length ? vendas.length / clientes.length : 0,
    ticket: vendas.length ? valorVendas / vendas.length : 0,
    // Quantos clientes chegaram a cada etapa (quem está em "Pagamento" já passou por "Carrinho").
    alcance: ETAPAS.map((_, i) => clientes.filter((c) => indiceEtapa(c.etapa) >= i).length),
  };
}

function blocoIndicador(rotulo, valor, detalhe) {
  return `<div class="indicador"><span class="indicador__rotulo">${rotulo}</span><strong class="indicador__valor">${valor}</strong><span class="indicador__detalhe">${detalhe}</span></div>`;
}

function graficoFunil(resumo) {
  const maximo = Math.max(1, resumo.alcance[0]);
  return ETAPAS.map((e, i) => {
    const n = resumo.alcance[i];
    const daAnterior = i ? (resumo.alcance[i - 1] ? n / resumo.alcance[i - 1] : 0) : null;
    const dica = `<strong>${esc(e.nome)}</strong><br>${n} de ${resumo.total} clientes chegaram aqui${daAnterior !== null ? `<br>${porcentagem(daAnterior)} da etapa anterior` : ""}`;
    return `
      <div class="funil-linha" tabindex="0" data-dica="${esc(dica)}" aria-label="${esc(e.nome)}: ${n} clientes">
        <span class="funil-linha__nome">${esc(e.nome)}</span>
        <span class="funil-linha__trilho" style="--largura:${Math.max(n ? 3 : 0, (n / maximo) * 100)}%"><span class="funil-linha__barra"></span><span class="funil-linha__valor">${n}</span></span>
        <span class="funil-linha__taxa">${daAnterior === null ? "" : porcentagem(daAnterior)}</span>
      </div>`;
  }).join("");
}

function cartaoCliente(c) {
  const produtos = c.interesses.map(produtoPorSku);
  const descricao = produtos.length
    ? `${esc(produtos[0].nome)}${produtos.length > 1 ? ` <span class="sutil">+${produtos.length - 1}</span>` : ""}`
    : '<span class="sutil">Sem produto ainda</span>';
  return `
    <li class="cartao-funil ${estadoFunil.destaque === c.id ? "cartao-funil--destaque" : ""}" draggable="true" data-id="${c.id}">
      <button type="button" class="cartao-funil__abrir" data-id="${c.id}" aria-label="Abrir conversa com ${esc(nomeCompleto(c))}">
        <span class="cartao-funil__topo">
          ${avatarHtml(c.id, nomeCompleto(c), "avatar--pequeno")}
          <strong>${esc(nomeCompleto(c))}</strong>
          <time>${quando(ultimaMensagem(c).ts)}</time>
        </span>
        <span class="cartao-funil__produto">${descricao}</span>
        <span class="cartao-funil__rodape">
          ${seloModo(c)}
          <strong>${valorInteresse(c) ? moeda(valorInteresse(c)) : "—"}</strong>
        </span>
      </button>
    </li>`;
}

function renderizarFunil() {
  const raiz = $("#app-funil");
  const resumo = resumoFunil();
  const porEtapa = Object.fromEntries(ETAPAS.map((e) => [e.id, estado.clientes.filter((c) => c.etapa === e.id)]));

  raiz.innerHTML = `
    <div class="funil">
      <header class="cabecalho-app">
        <div>
          <h2 class="titulo-grande">Funil de vendas</h2>
          <p class="cabecalho-app__sub">${resumo.total} clientes nas conversas · valores pelos produtos de interesse</p>
        </div>
      </header>

      <div class="funil__resumo">
        <div class="indicadores">
          ${blocoIndicador("Em negociação", moedaCurta(resumo.emNegociacao), `${resumo.abertos} clientes em aberto`)}
          ${blocoIndicador("Vendas fechadas", moedaCurta(resumo.valorVendas), `${resumo.vendas} ${resumo.vendas === 1 ? "venda" : "vendas"}`)}
          ${blocoIndicador("Conversão", porcentagem(resumo.conversao), "dos contatos viraram venda")}
          ${blocoIndicador("Ticket médio", resumo.ticket ? moedaCurta(resumo.ticket) : "—", "por venda fechada")}
        </div>
        <section class="painel-grafico funil__grafico" aria-label="Funil de conversão">
          <div class="painel-grafico__titulo"><h3>Conversão por etapa</h3><span>clientes que chegaram a cada etapa</span></div>
          <div class="funil-grafico">${graficoFunil(resumo)}</div>
        </section>
      </div>

      <div class="etapas-movel" role="tablist" aria-label="Etapas do funil">
        ${ETAPAS.map((e) => `
          <button type="button" role="tab" data-etapa-movel="${e.id}" aria-selected="${e.id === estadoFunil.etapaMovel}">
            ${esc(e.nome)}<span>${porEtapa[e.id].length}</span>
          </button>`).join("")}
      </div>

      <div class="quadro" id="quadro">
        ${ETAPAS.map((e) => `
          <section class="coluna ${e.id === estadoFunil.etapaMovel ? "coluna--movel" : ""}" data-etapa="${e.id}" aria-label="${esc(e.nome)}">
            <header class="coluna__topo">
              <span class="coluna__nome">${esc(e.nome)}</span>
              <span class="coluna__qtd">${porEtapa[e.id].length}</span>
              <span class="coluna__valor">${moedaCurta(porEtapa[e.id].reduce((s, c) => s + valorInteresse(c), 0))}</span>
            </header>
            <ul class="coluna__cartoes">
              ${porEtapa[e.id].map(cartaoCliente).join("") || '<li class="coluna__vazia">Arraste um cliente para cá</li>'}
            </ul>
          </section>`).join("")}
      </div>
    </div>`;
}

function iniciarFunil() {
  const raiz = $("#app-funil");

  raiz.addEventListener("click", (e) => {
    const aba = e.target.closest("[data-etapa-movel]");
    if (aba) {
      estadoFunil.etapaMovel = aba.dataset.etapaMovel;
      renderizarFunil();
      return;
    }
    const cartao = e.target.closest(".cartao-funil__abrir");
    if (cartao) {
      abrirApp("chats");
      abrirConversa(cartao.dataset.id, { info: true });
    }
  });

  raiz.addEventListener("dragstart", (e) => {
    const cartao = e.target.closest(".cartao-funil");
    if (!cartao) return;
    e.dataTransfer.setData("text/plain", cartao.dataset.id);
    e.dataTransfer.effectAllowed = "move";
    requestAnimationFrame(() => cartao.classList.add("cartao-funil--arrastando"));
  });
  raiz.addEventListener("dragend", (e) => e.target.closest?.(".cartao-funil")?.classList.remove("cartao-funil--arrastando"));
  raiz.addEventListener("dragover", (e) => {
    const coluna = e.target.closest(".coluna");
    if (!coluna) return;
    e.preventDefault();
    $$(".coluna--alvo", raiz).forEach((c) => c !== coluna && c.classList.remove("coluna--alvo"));
    coluna.classList.add("coluna--alvo");
  });
  raiz.addEventListener("dragleave", (e) => {
    const coluna = e.target.closest(".coluna");
    if (coluna && !coluna.contains(e.relatedTarget)) coluna.classList.remove("coluna--alvo");
  });
  raiz.addEventListener("drop", (e) => {
    const coluna = e.target.closest(".coluna");
    const cliente = clientePorId(e.dataTransfer.getData("text/plain"));
    if (!coluna || !cliente) return;
    e.preventDefault();
    cliente.etapa = coluna.dataset.etapa;
    estadoFunil.destaque = cliente.id;
    salvar();
    atualizarPainel();
  });

  raiz.addEventListener("pointerover", (e) => {
    const linha = e.target.closest("[data-dica]");
    if (linha) mostrarDica(linha, linha.dataset.dica);
  });
  raiz.addEventListener("pointerout", (e) => {
    if (e.target.closest("[data-dica]")) esconderDica();
  });
  raiz.addEventListener("focusin", (e) => {
    const linha = e.target.closest("[data-dica]");
    if (linha) mostrarDica(linha, linha.dataset.dica);
  });
  raiz.addEventListener("focusout", esconderDica);
}

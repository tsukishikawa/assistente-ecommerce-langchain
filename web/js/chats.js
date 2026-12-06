/* App Chats: lista de conversas, conversa no estilo do WhatsApp e painel com os dados do cliente. */
"use strict";

const ICONES = {
  ia: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5c.4 2.9 1.6 4.1 4.5 4.5-2.9.4-4.1 1.6-4.5 4.5-.4-2.9-1.6-4.1-4.5-4.5 2.9-.4 4.1-1.6 4.5-4.5Z M12.5 10c.2 1.4.8 2 2.2 2.2-1.4.2-2 .8-2.2 2.2-.2-1.4-.8-2-2.2-2.2 1.4-.2 2-.8 2.2-2.2Z" fill="currentColor"/></svg>',
  pessoa: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="5.2" r="2.8" fill="currentColor"/><path d="M2.5 14c.4-3 2.6-4.6 5.5-4.6s5.1 1.6 5.5 4.6" fill="currentColor"/></svg>',
  relogio: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M8 4.8V8l2.2 1.4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
  ferramenta: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10.6 2.2a3.4 3.4 0 0 0-3.9 4.5L2.4 11a1.5 1.5 0 0 0 2.1 2.1l4.3-4.3a3.4 3.4 0 0 0 4.5-3.9l-2 2-1.8-.4-.4-1.8 2-2Z" fill="currentColor"/></svg>',
  vistos: '<svg viewBox="0 0 18 12" aria-hidden="true"><path d="m1 6.5 3 3 6-7M7.5 9.5l.5.3 6-7.3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  fechar: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
  balao: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 18.5V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2H8.5L4 20.5v-2Z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/></svg>',
  funil: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16l-6 7.5V18l-4 2v-7.5L4 5Z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/></svg>',
  maos: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="3.5" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M5 20c.6-3.8 3.3-6 7-6s6.4 2.2 7 6" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>',
};

const PERGUNTAS_EXEMPLO = [
  "Quanto fica o mouse sem fio com o cupom PERIFERICOS15 e frete para o CEP 01310-100?",
  "Meu nome é Ana Lima, moro em Recife. Vocês têm fone com cancelamento de ruído?",
  "Se eu não gostar do produto, posso devolver?",
  "Quero o monitor e o teclado com o cupom AURORA50, CEP 30140-071. Quanto fica?",
  "Quero falar com um atendente, por favor",
];
let proximaPergunta = 0;

const espera = (ms) => new Promise((resolver) => setTimeout(resolver, ms));

/* ---------- Textos de apoio ---------- */

function textoModo(cliente) {
  if (estado.digitando.has(cliente.id)) return "Lia está digitando…";
  if (cliente.modo === "ia") return "Atendido pela Lia (IA)";
  if (cliente.modo === "fila") return "Aguardando um atendente";
  const atendente = atendentePorId(cliente.atendente);
  return `Com ${atendente.id === OPERADORA_ID ? "você" : atendente.nome}`;
}

function seloModo(cliente) {
  if (cliente.modo === "ia") return `<span class="selo selo--ia">${ICONES.ia}IA</span>`;
  if (cliente.modo === "fila") return `<span class="selo selo--fila">${ICONES.relogio}Fila</span>`;
  const atendente = atendentePorId(cliente.atendente);
  return `<span class="selo selo--humano">${ICONES.pessoa}${esc(atendente.nome.split(" ")[0])}</span>`;
}

function autorDaMensagem(m) {
  if (m.de === "ia") return "Lia";
  if (m.de === "humano") return atendentePorId(m.autor)?.nome.split(" ")[0] || "Equipe";
  return "";
}

function previa(cliente) {
  if (estado.digitando.has(cliente.id)) return '<em class="previa--digitando">digitando…</em>';
  const m = ultimaMensagem(cliente);
  if (m.de === "sistema") return `<em>${esc(m.texto)}</em>`;
  const autor = autorDaMensagem(m);
  return `${autor ? `<span class="previa__autor">${esc(autor)}:</span> ` : ""}${esc(m.texto)}`;
}

function formatarTexto(texto) {
  return esc(texto)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([\w-]+\.md)\]/g, '<span class="citacao" title="Fonte: dados/politicas/$1">$1</span>')
    .replace(/^\s*[-*] /gm, "• ")
    .replace(/\n/g, "<br>");
}

/* ---------- Lista ---------- */

function clientesFiltrados() {
  const termo = normalizar(estado.busca.trim());
  return estado.clientes
    .filter((c) => {
      if (estado.filtro === "naolidas" && !c.naoLidas) return false;
      if (["ia", "humano", "fila"].includes(estado.filtro) && c.modo !== estado.filtro) return false;
      if (!termo) return true;
      return normalizar(`${nomeCompleto(c)} ${c.telefone || ""} ${c.mensagens.map((m) => m.texto).join(" ")}`).includes(termo);
    })
    .sort((a, b) => ultimaMensagem(b).ts - ultimaMensagem(a).ts);
}

function renderizarLista() {
  const itens = clientesFiltrados();
  const total = estado.clientes.length;
  $("#lista-contagem").textContent = `${total} ${total === 1 ? "conversa" : "conversas"}`;
  $$("#filtros [data-filtro]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.filtro === estado.filtro)));
  $("#lista-conversas").innerHTML = itens.length
    ? itens.map((c) => `
      <li>
        <button class="item-conversa" type="button" data-id="${c.id}" ${c.id === estado.ativoId ? 'aria-current="true"' : ""}>
          ${avatarHtml(c.id, nomeCompleto(c))}
          <span class="item-conversa__corpo">
            <span class="item-conversa__linha">
              <strong class="item-conversa__nome">${esc(nomeCompleto(c))}</strong>
              <time class="item-conversa__hora ${c.naoLidas ? "item-conversa__hora--nova" : ""}">${quando(ultimaMensagem(c).ts)}</time>
            </span>
            <span class="item-conversa__linha">
              <span class="item-conversa__previa">${previa(c)}</span>
              ${c.naoLidas ? `<span class="contador" aria-label="${c.naoLidas} não lidas">${c.naoLidas}</span>` : ""}
            </span>
            <span class="item-conversa__meta">${seloModo(c)}<span>${esc(etapaPorId(c.etapa).nome)}</span></span>
          </span>
        </button>
      </li>`).join("")
    : `<li class="lista__vazia">Nenhuma conversa ${estado.busca ? `com “${esc(estado.busca)}”` : "neste filtro"}.</li>`;
}

/* ---------- Conversa ---------- */

/* perspectiva "loja": o cliente fica à esquerda (Chats). "usuario": quem escreve fica à direita (app Lia). */
function renderizarMensagens(cliente, { perspectiva = "loja" } = {}) {
  const partes = [];
  let diaAnterior = null;
  cliente.mensagens.forEach((m, i) => {
    const dia = inicioDoDia(m.ts);
    if (dia !== diaAnterior) {
      partes.push(`<div class="msg-dia"><span>${rotuloDia(m.ts)}</span></div>`);
      diaAnterior = dia;
    }
    if (m.de === "sistema") {
      partes.push(`<div class="msg-sistema ${m.erro ? "msg-sistema--erro" : ""}"><span>${esc(m.texto)} · ${hora(m.ts)}</span></div>`);
      return;
    }
    const saida = perspectiva === "usuario" ? m.de === "cliente" : m.de !== "cliente";
    const anterior = cliente.mensagens[i - 1];
    const proxima = cliente.mensagens[i + 1];
    const mesmoAutor = (a) => a && a.de === m.de && a.autor === m.autor && inicioDoDia(a.ts) === dia;
    const inicioGrupo = !mesmoAutor(anterior);
    const fimGrupo = !mesmoAutor(proxima);
    const autor = perspectiva === "loja" && saida && inicioGrupo
      ? `<span class="balao__autor">${m.de === "ia" ? `${ICONES.ia}Lia · IA` : `${ICONES.pessoa}${esc(autorDaMensagem(m))} · Atendente`}</span>`
      : "";
    const ferramentas = m.ferramentas?.length
      ? `<div class="ferramentas" aria-label="Ferramentas usadas pela IA">${m.ferramentas.map((f) => `<span>${ICONES.ferramenta}${esc(f)}</span>`).join("")}</div>`
      : m.demo ? '<div class="ferramentas"><span class="ferramentas__demo">modo demonstração</span></div>' : "";
    partes.push(`
      <div class="msg ${saida ? "msg--saida" : "msg--entrada"} ${m.de === "humano" ? "msg--humano" : ""} ${fimGrupo ? "msg--cauda" : ""} ${inicioGrupo ? "msg--inicio" : ""}">
        <div class="balao">
          ${autor}
          <span class="balao__texto">${formatarTexto(m.texto)}</span>
          <span class="balao__meta"><time>${hora(m.ts)}</time>${saida ? ICONES.vistos : ""}</span>
        </div>
        ${ferramentas}
      </div>`);
  });
  if (estado.digitando.has(cliente.id)) {
    const lado = perspectiva === "usuario" ? "msg--entrada" : "msg--saida";
    partes.push(`<div class="msg ${lado} msg--cauda msg--inicio"><div class="balao balao--digitando" aria-label="Lia está digitando"><i></i><i></i><i></i></div></div>`);
  }
  return partes.join("");
}

function renderizarConversa({ rolar = false } = {}) {
  const cliente = clienteAtivo();
  const conversa = $("#conversa");
  conversa.classList.toggle("conversa--vazia", !cliente);
  if (!cliente) return;

  const area = $("#mensagens");
  const pertoDoFim = area.scrollHeight - area.scrollTop - area.clientHeight < 120;

  const avatar = $("#conversa-avatar");
  avatar.dataset.cor = corAvatar(cliente.id);
  avatar.textContent = iniciais(nomeCompleto(cliente));
  $("#conversa-nome").textContent = nomeCompleto(cliente);
  const status = $("#conversa-status");
  status.textContent = textoModo(cliente);
  status.classList.toggle("conversa__status--digitando", estado.digitando.has(cliente.id));

  const comOperadora = cliente.modo === "humano" && cliente.atendente === OPERADORA_ID;
  const assumir = $("#assumir");
  assumir.textContent = comOperadora ? "Devolver à IA" : "Assumir";
  assumir.classList.toggle("botao-assumir--ativo", comOperadora);

  const outros = estado.clientes.filter((c) => c.id !== cliente.id).reduce((soma, c) => soma + c.naoLidas, 0);
  $("#voltar-contador").textContent = outros || "";

  area.innerHTML = renderizarMensagens(cliente);
  if (rolar || pertoDoFim) area.scrollTop = area.scrollHeight;

  $$("#compositor [data-modo]").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.modo === estado.modoEnvio)));
  $("#compositor").dataset.modo = estado.modoEnvio;
  $("#campo-mensagem").placeholder = estado.modoEnvio === "cliente"
    ? `Escreva como ${cliente.anonimo ? "o cliente" : cliente.nome}…`
    : "Responder como atendente…";
}

/* ---------- Painel do cliente ---------- */

function linhaDado(rotulo, valor) {
  return valor ? `<div class="dado"><dt>${rotulo}</dt><dd>${valor}</dd></div>` : "";
}

function renderizarInfo() {
  const cliente = clienteAtivo();
  const painel = $("#info");
  if (!cliente) {
    painel.innerHTML = "";
    return;
  }
  const contou = extrairInformacoes(cliente);
  const comOperadora = cliente.modo === "humano" && cliente.atendente === OPERADORA_ID;
  const desde = cliente.desde ? FORMATO_MES_ANO.format(new Date(`${cliente.desde}T12:00`)) : "";
  const total = valorInteresse(cliente);
  const atendente = atendentePorId(cliente.atendente);

  painel.innerHTML = `
    <div class="info__topo">
      <span>Dados do contato</span>
      <button class="botao-texto" type="button" data-acao="fechar-info">OK</button>
    </div>
    <div class="info__rolagem">
      <div class="info__perfil">
        ${avatarHtml(cliente.id, nomeCompleto(cliente), "avatar--grande")}
        <h3>${esc(nomeCompleto(cliente))}</h3>
        <p>${esc(cliente.telefone || "Telefone não informado")}</p>
        <div class="info__acoes">
          <button type="button" data-acao="mensagem">${ICONES.balao}<span>Mensagem</span></button>
          <button type="button" data-acao="ver-funil">${ICONES.funil}<span>Funil</span></button>
          <button type="button" data-acao="${comOperadora ? "devolver" : "assumir"}">${comOperadora ? ICONES.ia : ICONES.maos}<span>${comOperadora ? "Devolver" : "Assumir"}</span></button>
        </div>
      </div>

      <section class="cartao">
        <h4>Cadastro</h4>
        <dl>
          ${linhaDado("Nome", esc(cliente.nome) || '<span class="sutil">Ainda não informou</span>')}
          ${linhaDado("Sobrenome", esc(cliente.sobrenome) || '<span class="sutil">Ainda não informou</span>')}
          ${linhaDado("Telefone", esc(cliente.telefone))}
          ${linhaDado("E-mail", esc(cliente.email))}
          ${linhaDado("Cidade", esc(cliente.cidade))}
          ${linhaDado("Cliente desde", esc(desde))}
          ${linhaDado("Pedidos", cliente.pedidos ? `${cliente.pedidos} · ${moeda(cliente.gasto)}` : "Nenhum ainda")}
        </dl>
      </section>

      <section class="cartao">
        <h4>O que contou na conversa</h4>
        ${contou.length
          ? `<ul class="contou">${contou.map((i) => `
              <li>
                <span class="contou__rotulo">${esc(i.rotulo)}</span>
                <span class="contou__valor">${esc(i.valor)}</span>
                <time>${hora(i.ts)}</time>
              </li>`).join("")}</ul>`
          : '<p class="sutil">Nada ainda. Nome, CEP, e-mail, telefone, cupom e produtos citados pelo cliente aparecem aqui.</p>'}
      </section>

      <section class="cartao">
        <h4>Etapa do funil</h4>
        <div class="etapas" role="radiogroup" aria-label="Etapa do funil">
          ${ETAPAS.map((e, i) => `
            <button type="button" role="radio" data-etapa="${e.id}" aria-checked="${e.id === cliente.etapa}"
              class="${i < indiceEtapa(cliente.etapa) ? "etapas__feita" : ""}">${esc(e.nome)}</button>`).join("")}
        </div>
      </section>

      ${cliente.interesses.length ? `
      <section class="cartao">
        <h4>Interesse</h4>
        <ul class="produtos">
          ${cliente.interesses.map((sku) => {
            const p = produtoPorSku(sku);
            return `<li><span><strong>${esc(p.nome)}</strong><small>${p.sku} · ${p.estoque ? `${p.estoque} em estoque` : "esgotado"}</small></span><span>${moeda(p.preco)}</span></li>`;
          }).join("")}
          <li class="produtos__total"><span>Total em produtos</span><span>${moeda(total)}</span></li>
        </ul>
      </section>` : ""}

      <section class="cartao">
        <h4>Atendimento</h4>
        <dl>
          ${linhaDado("Quem atende", cliente.modo === "ia" ? "Lia (IA)" : cliente.modo === "fila" ? "Na fila, aguardando um humano" : esc(atendente.nome))}
          ${linhaDado("Mensagens", String(cliente.mensagens.filter((m) => m.de !== "sistema").length))}
        </dl>
        ${cliente.tags.length ? `<div class="tags">${cliente.tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div>` : ""}
      </section>
    </div>`;
}

function renderizarChats(opcoes) {
  renderizarLista();
  renderizarConversa(opcoes);
  renderizarInfo();
}

/* ---------- Ações ---------- */

function abrirConversa(id, { info = false } = {}) {
  const cliente = clientePorId(id);
  if (!cliente) return;
  estado.ativoId = id;
  cliente.naoLidas = 0;
  const chats = $("#chats");
  chats.dataset.vista = "conversa";
  if (info) chats.dataset.info = "aberto";
  else if (!matchMedia("(min-width: 1200px)").matches) chats.dataset.info = "fechado";
  salvar();
  atualizarPainel({ rolar: true });
}

function abrirInfo(abrir = true) {
  $("#chats").dataset.info = abrir ? "aberto" : "fechado";
  atualizarPainel();
}

function nota(cliente, texto) {
  cliente.mensagens.push({ de: "sistema", texto, ts: Date.now() });
}

function assumirConversa(cliente) {
  const nome = atendentePorId(OPERADORA_ID).nome.split(" ")[0];
  cliente.modo = "humano";
  cliente.atendente = OPERADORA_ID;
  nota(cliente, `${nome} assumiu a conversa`);
}

function devolverParaIa(cliente) {
  cliente.modo = "ia";
  delete cliente.atendente;
  nota(cliente, "Conversa devolvida para a Lia (IA)");
}

function alternarAtendimento(cliente) {
  if (cliente.modo === "humano" && cliente.atendente === OPERADORA_ID) devolverParaIa(cliente);
  else assumirConversa(cliente);
  salvar();
  atualizarPainel({ rolar: true });
}

function mensagemDeErro(erro) {
  return erro.name === "AbortError" ? "a resposta demorou demais" : erro.message;
}

async function enviarComoCliente(cliente, texto) {
  cliente.mensagens.push({ de: "cliente", texto, ts: Date.now() });
  const pediuHumano = analisarMensagemDoCliente(cliente, texto);
  if (pediuHumano && cliente.modo === "ia") {
    cliente.modo = "fila";
    nota(cliente, "O cliente pediu um atendente e entrou na fila");
  }
  salvar();
  atualizarPainel({ rolar: true });
  if (cliente.modo !== "ia") return;

  estado.digitando.add(cliente.id);
  atualizarPainel({ rolar: true });
  try {
    if (estado.api.estado === "conectada") {
      const { resposta, ferramentas } = await perguntarIa(cliente, texto);
      cliente.mensagens.push({ de: "ia", texto: resposta, ferramentas, ts: Date.now() });
    } else {
      await espera(700 + Math.random() * 700);
      cliente.mensagens.push({ de: "ia", texto: respostaDemo(cliente, texto), demo: true, ts: Date.now() });
    }
  } catch (erro) {
    cliente.mensagens.push({ de: "sistema", texto: `A IA não respondeu: ${mensagemDeErro(erro)}`, erro: true, ts: Date.now() });
  } finally {
    estado.digitando.delete(cliente.id);
    salvar();
    atualizarPainel();
  }
}

function enviarComoAtendente(cliente, texto) {
  if (!(cliente.modo === "humano" && cliente.atendente === OPERADORA_ID)) assumirConversa(cliente);
  cliente.mensagens.push({ de: "humano", autor: OPERADORA_ID, texto, ts: Date.now() });
  salvar();
  atualizarPainel({ rolar: true });
}

function novaConversa() {
  const numero = estado.clientes.filter((c) => c.apelido).length + 1;
  const id = `visitante-${Date.now().toString(36)}`;
  estado.clientes.unshift({
    id, anonimo: true, apelido: `Visitante #${numero}`, nome: "", sobrenome: "", telefone: "", cidade: "",
    desde: new Date().toISOString().slice(0, 10), etapa: "novo", modo: "ia", tags: ["Novo"], interesses: [],
    pedidos: 0, gasto: 0, naoLidas: 0, sessao: novaSessao(id),
    mensagens: [{ de: "sistema", texto: "Nova conversa. Escreva como se fosse o cliente", ts: Date.now() }],
  });
  estado.modoEnvio = "cliente";
  estado.filtro = "todas";
  estado.busca = "";
  $("#busca").value = "";
  abrirConversa(id);
  $("#campo-mensagem").focus();
}

function ajustarAlturaCampo() {
  const campo = $("#campo-mensagem");
  campo.style.height = "auto";
  campo.style.height = `${Math.min(campo.scrollHeight, 132)}px`;
}

function iniciarChats() {
  $("#lista-conversas").addEventListener("click", (e) => {
    const item = e.target.closest(".item-conversa");
    if (item) abrirConversa(item.dataset.id);
  });

  $("#filtros").addEventListener("click", (e) => {
    const botao = e.target.closest("[data-filtro]");
    if (!botao) return;
    estado.filtro = botao.dataset.filtro;
    renderizarLista();
  });

  $("#busca").addEventListener("input", (e) => {
    estado.busca = e.target.value;
    renderizarLista();
  });

  $("#nova-conversa").addEventListener("click", novaConversa);
  $("#voltar").addEventListener("click", () => {
    const chats = $("#chats");
    chats.dataset.vista = "lista";
    chats.dataset.info = "fechado";
    atualizarPainel();
  });
  $("#abrir-info").addEventListener("click", () => abrirInfo($("#chats").dataset.info !== "aberto"));
  $("#botao-info").addEventListener("click", () => abrirInfo($("#chats").dataset.info !== "aberto"));
  $("#assumir").addEventListener("click", () => alternarAtendimento(clienteAtivo()));

  $("#info").addEventListener("click", (e) => {
    const cliente = clienteAtivo();
    const etapa = e.target.closest("[data-etapa]");
    if (etapa) {
      cliente.etapa = etapa.dataset.etapa;
      salvar();
      atualizarPainel();
      return;
    }
    const acao = e.target.closest("[data-acao]")?.dataset.acao;
    if (acao === "fechar-info") abrirInfo(false);
    if (acao === "mensagem") {
      if (!matchMedia("(min-width: 1200px)").matches) abrirInfo(false);
      $("#campo-mensagem").focus();
    }
    if (acao === "ver-funil") abrirApp("funil", { destaque: cliente.id });
    if (acao === "assumir" || acao === "devolver") alternarAtendimento(cliente);
  });

  $("#compositor").addEventListener("click", (e) => {
    const modo = e.target.closest("[data-modo]");
    if (!modo) return;
    estado.modoEnvio = modo.dataset.modo;
    renderizarConversa();
    $("#campo-mensagem").focus();
  });

  $("#sugestao").addEventListener("click", () => {
    const campo = $("#campo-mensagem");
    campo.value = PERGUNTAS_EXEMPLO[proximaPergunta++ % PERGUNTAS_EXEMPLO.length];
    estado.modoEnvio = "cliente";
    renderizarConversa();
    ajustarAlturaCampo();
    campo.focus();
  });

  const campo = $("#campo-mensagem");
  campo.addEventListener("input", ajustarAlturaCampo);
  campo.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      $("#compositor").requestSubmit();
    }
  });

  $("#compositor").addEventListener("submit", (e) => {
    e.preventDefault();
    const cliente = clienteAtivo();
    const texto = campo.value.trim();
    if (!cliente || !texto) return;
    campo.value = "";
    ajustarAlturaCampo();
    if (estado.modoEnvio === "cliente") enviarComoCliente(cliente, texto);
    else enviarComoAtendente(cliente, texto);
  });
}

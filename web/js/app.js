/* Área de trabalho: dock, janela, barra de menu e inicialização do painel. */
"use strict";

const NOMES_APPS = { chats: "Chats", funil: "Funil de vendas", atendimento: "Atendimento", lia: "Lia" };
const ORDEM_APPS = ["chats", "funil", "atendimento", "lia"];
const appsAbertos = new Set();

function renderizarAppAtual(opcoes) {
  if (estado.app === "chats") renderizarChats(opcoes);
  if (estado.app === "funil") renderizarFunil();
  if (estado.app === "atendimento") renderizarAtendimento();
  if (estado.app === "lia") renderizarLia(opcoes);
}

function atualizarDock() {
  const naoLidas = estado.clientes.reduce((s, c) => s + c.naoLidas, 0);
  const fila = estado.clientes.filter((c) => c.modo === "fila").length;
  const badges = { chats: [$("#badge-chats"), naoLidas], atendimento: [$("#badge-atendimento"), fila] };
  for (const [elemento, valor] of Object.values(badges)) {
    elemento.hidden = !valor;
    elemento.textContent = valor > 99 ? "99+" : valor;
  }
  $$(".dock__item").forEach((item) => {
    const app = item.dataset.app;
    item.classList.toggle("dock__item--aberto", appsAbertos.has(app));
    if (app === estado.app && estado.janelaAberta) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  document.title = naoLidas ? `(${naoLidas}) Aurora · Painel de atendimento` : "Aurora · Painel de atendimento";
}

function atualizarCorpo() {
  const emConversa = estado.app === "chats" && estado.janelaAberta && $("#chats").dataset.vista === "conversa";
  document.body.dataset.foco = emConversa ? "conversa" : "";
}

function atualizarPainel(opcoes) {
  renderizarAppAtual(opcoes);
  atualizarDock();
  atualizarCorpo();
}

function abrirApp(app, { destaque = null } = {}) {
  const trocou = app !== estado.app || !estado.janelaAberta;
  estado.app = app;
  estado.janelaAberta = true;
  appsAbertos.add(app);
  esconderDica();

  if (app === "funil") {
    estadoFunil.destaque = destaque;
    if (destaque) estadoFunil.etapaMovel = clientePorId(destaque).etapa;
  }

  $$(".app").forEach((el) => (el.hidden = el.dataset.app !== app));
  $("#janela-nome").textContent = NOMES_APPS[app];
  $("#menu-app").textContent = NOMES_APPS[app];

  const janela = $("#janela");
  janela.classList.remove("janela--fechada");
  if (trocou) {
    janela.classList.remove("janela--abrindo");
    void janela.offsetWidth; // reinicia a animação
    janela.classList.add("janela--abrindo");
  }
  atualizarPainel({ rolar: app === "chats" || app === "lia" });
  if (app === "lia" && matchMedia("(hover: hover)").matches) $("#lia-campo").focus();
}

function fecharJanela() {
  estado.janelaAberta = false;
  esconderDica();
  $("#janela").classList.add("janela--fechada");
  atualizarDock();
  atualizarCorpo();
}

function alternarMaximizar() {
  estado.maximizada = !estado.maximizada;
  $("#janela").classList.toggle("janela--max", estado.maximizada);
}

/* ---------- Barra de menu ---------- */

const FORMATO_MENU = new Intl.DateTimeFormat("pt-BR", { weekday: "short", day: "numeric", month: "short" });
const FORMATO_DATA_GRANDE = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" });

function atualizarRelogio() {
  const agora = new Date();
  const h = hora(agora);
  const dia = FORMATO_MENU.format(agora).replace(/\./g, "").replace(/,/g, "");
  $("#relogio").textContent = `${dia.charAt(0).toUpperCase()}${dia.slice(1)}  ${h}`;
  $("#relogio-movel").textContent = h;
  $("#relogio-grande").textContent = h;
  $("#data-grande").textContent = FORMATO_DATA_GRANDE.format(agora);
}

function atualizarStatusIa() {
  const botao = $("#status-ia");
  const { api } = estado;
  botao.dataset.estado = api.estado;
  const textos = {
    verificando: ["Verificando a IA…", "Conferindo se o servidor e o modelo estão prontos"],
    conectada: [`IA conectada · ${api.modelo}`, `As respostas vêm do agente (${api.provedor}, ${api.modelo}). Clique para verificar de novo.`],
    indisponivel: ["IA indisponível · demonstração", `${api.erro || "O modelo não está pronto."} Clique para verificar de novo.`],
    demo: ["Modo demonstração", API_REMOTA
      ? "O servidor do agente não respondeu. Clique para tentar de novo."
      : "Servidor não encontrado: rode python servidor.py para conversar com o agente de verdade. Clique para verificar de novo."],
    acordando: ["Acordando o servidor…", "O servidor gratuito dorme quando ninguém usa e leva até um minuto para acordar. Pode mandar mensagem: ela espera."],
    codigo: ["Digite o código de acesso", "O agente é protegido por um código. Clique para digitá-lo; até lá, as respostas são de demonstração."],
  };
  const [texto, titulo] = textos[api.estado];
  $(".status-ia__texto", botao).textContent = texto;
  botao.title = titulo;
  if (estado.app === "lia" && estado.janelaAberta) renderizarLia();
}

const MAXIMO_TENTATIVAS_ACORDAR = 15;
let tentativasAcordar = 0;
let verificando = false;

/* Confere o servidor de novo. Se ele estiver acordando, continua conferindo a cada poucos segundos. */
async function reverificarIa({ silencioso = false } = {}) {
  if (verificando) return;
  verificando = true;
  if (!silencioso) {
    estado.api = { estado: "verificando" };
    atualizarStatusIa();
  }
  try {
    await verificarApi();
  } finally {
    verificando = false;
  }
  if (estado.api.estado === "acordando") {
    if (++tentativasAcordar <= MAXIMO_TENTATIVAS_ACORDAR) setTimeout(() => reverificarIa({ silencioso: true }), 4000);
    else estado.api = { estado: "demo" };
  } else {
    tentativasAcordar = 0;
  }
  atualizarStatusIa();
}

/* ---------- Código de acesso ---------- */

function pedirCodigo() {
  const dialogo = $("#dialogo-codigo");
  if (dialogo.open) return;
  $("#erro-codigo").hidden = true;
  $("#campo-codigo").value = "";
  dialogo.showModal();
}

async function enviarCodigo(e) {
  e.preventDefault();
  const codigo = $("#campo-codigo").value.trim();
  if (!codigo) return;
  const botao = $("#entrar-codigo");
  botao.disabled = true;
  botao.textContent = "Conferindo…";
  salvarCodigo(codigo);
  await reverificarIa({ silencioso: true });
  botao.disabled = false;
  botao.textContent = "Entrar";
  if (estado.api.estado === "codigo") {
    salvarCodigo("");
    $("#erro-codigo").hidden = false;
    $("#campo-codigo").select();
  } else {
    $("#dialogo-codigo").close();
  }
}

function restaurarDemonstracao() {
  if (!confirm("Restaurar as conversas de demonstração? As mensagens novas, a conversa com a Lia e as mudanças no funil serão apagadas.")) return;
  try {
    localStorage.removeItem(CHAVE_ARMAZENAMENTO);
  } catch {
    /* nada para apagar */
  }
  estado.clientes = clientesIniciais();
  estado.ativoId = null;
  estado.digitando.clear();
  novaConversaLia();
  $("#chats").dataset.vista = "lista";
  $("#chats").dataset.info = "fechado";
  salvar();
  atualizarPainel();
}

/* ---------- Início ---------- */

function iniciar() {
  estado.clientes = carregarClientes();
  iniciarChats();
  iniciarFunil();
  iniciarAtendimento();
  iniciarLia();

  $("#dock").addEventListener("click", (e) => {
    const item = e.target.closest(".dock__item");
    if (!item) return;
    if (item.dataset.app === estado.app && estado.janelaAberta && matchMedia("(min-width: 761px)").matches) {
      // Como no macOS: clicar no app que já está na frente não faz nada além de um leve "pulo".
      item.classList.remove("dock__item--pulo");
      void item.offsetWidth;
      item.classList.add("dock__item--pulo");
      return;
    }
    abrirApp(item.dataset.app);
  });

  $("#janela-fechar").addEventListener("click", fecharJanela);
  $("#janela-minimizar").addEventListener("click", fecharJanela);
  $("#janela-maximizar").addEventListener("click", alternarMaximizar);
  $(".janela__titulo").addEventListener("dblclick", (e) => {
    if (!e.target.closest("button")) alternarMaximizar();
  });
  $("#status-ia").addEventListener("click", () => (estado.api.estado === "codigo" ? pedirCodigo() : reverificarIa()));
  $("#form-codigo").addEventListener("submit", enviarCodigo);
  $("#codigo-depois").addEventListener("click", () => $("#dialogo-codigo").close());
  $("#restaurar").addEventListener("click", restaurarDemonstracao);

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && ["1", "2", "3", "4"].includes(e.key)) {
      e.preventDefault();
      abrirApp(ORDEM_APPS[Number(e.key) - 1]);
    }
    if (e.key === "Escape" && estado.app === "chats" && $("#chats").dataset.info === "aberto") abrirInfo(false);
  });

  // Num monitor grande, já abre a conversa mais recente, como um app de mensagens.
  if (matchMedia("(min-width: 900px)").matches) {
    estado.ativoId = clientesFiltrados()[0]?.id ?? null;
    if (estado.ativoId) {
      clienteAtivo().naoLidas = 0;
      $("#chats").dataset.vista = "conversa";
    }
  }
  abrirApp("chats");
  atualizarRelogio();
  setInterval(atualizarRelogio, 10000);
  setInterval(() => estado.janelaAberta && estado.app === "chats" && renderizarLista(), 60000);

  atualizarStatusIa();
  reverificarIa().then(() => estado.api.estado === "codigo" && pedirCodigo());
}

document.addEventListener("DOMContentLoaded", iniciar);

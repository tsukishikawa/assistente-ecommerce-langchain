/* Estado do painel, formatação, extração de dados das conversas e comunicação com o servidor. */
"use strict";

const VERSAO_DADOS = 1;
const CHAVE_ARMAZENAMENTO = "aurora-painel";

const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];

function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/* ---------- Formatação ---------- */

const FORMATO_MOEDA = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const FORMATO_MOEDA_CURTA = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 });
const FORMATO_HORA = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" });
const FORMATO_DIA = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" });
const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit" });
const FORMATO_SEMANA = new Intl.DateTimeFormat("pt-BR", { weekday: "long" });
const FORMATO_MES_ANO = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric" });

const moeda = (valor) => FORMATO_MOEDA.format(valor);
const moedaCurta = (valor) => (valor >= 10000 ? FORMATO_MOEDA_CURTA.format(valor) : moeda(valor));
const hora = (ts) => FORMATO_HORA.format(ts);
const porcentagem = (fracao) => `${Math.round(fracao * 100)}%`;

function inicioDoDia(ts) {
  const d = new Date(ts);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

function diasAtras(ts) {
  return Math.round((inicioDoDia(Date.now()) - inicioDoDia(ts)) / 86400000);
}

/* Horário curto para a lista de conversas: 14:02, Ontem, sábado ou 05/12/26. */
function quando(ts) {
  const dias = diasAtras(ts);
  if (dias === 0) return hora(ts);
  if (dias === 1) return "Ontem";
  if (dias < 7) return FORMATO_SEMANA.format(ts);
  return FORMATO_DATA.format(ts);
}

function rotuloDia(ts) {
  const dias = diasAtras(ts);
  if (dias === 0) return "Hoje";
  if (dias === 1) return "Ontem";
  return FORMATO_DIA.format(ts);
}

function duracao(segundos) {
  if (segundos < 60) return `${segundos} s`;
  const min = Math.floor(segundos / 60);
  const seg = segundos % 60;
  return seg ? `${min} min ${seg} s` : `${min} min`;
}

/* ---------- Pessoas e produtos ---------- */

const produtoPorSku = (sku) => CATALOGO.find((p) => p.sku === sku);
const atendentePorId = (id) => ATENDENTES.find((a) => a.id === id);
const etapaPorId = (id) => ETAPAS.find((e) => e.id === id);
const indiceEtapa = (id) => ETAPAS.findIndex((e) => e.id === id);

function nomeCompleto(cliente) {
  return cliente.nome ? `${cliente.nome} ${cliente.sobrenome || ""}`.trim() : cliente.apelido;
}

function iniciais(nome) {
  const partes = nome.replace(/#\d+/, "").trim().split(/\s+/).filter(Boolean);
  if (!partes.length) return "?";
  const primeira = partes[0][0];
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : "";
  return (primeira + ultima).toUpperCase();
}

function corAvatar(id) {
  let soma = 0;
  for (const c of id) soma = (soma * 31 + c.charCodeAt(0)) >>> 0;
  return (soma % 6) + 1;
}

function avatarHtml(id, nome, classe = "") {
  return `<span class="avatar ${classe}" data-cor="${corAvatar(id)}" aria-hidden="true">${esc(iniciais(nome))}</span>`;
}

function valorInteresse(cliente) {
  return cliente.interesses.reduce((total, sku) => total + (produtoPorSku(sku)?.preco || 0), 0);
}

/* ---------- O que o cliente contou na conversa ---------- */

const MAIUSCULA = "A-ZÀ-Ý";
const MINUSCULA = "a-zà-ÿ";
const NOME_PROPRIO = `[${MAIUSCULA}][${MINUSCULA}]+(?:\\s+(?:d[aeo]s?\\s+)?[${MAIUSCULA}][${MINUSCULA}]+){0,3}`;

const PADROES = {
  nome: new RegExp(`(?:[Mm]eu nome é|[Mm]e chamo|[Aa]qui é (?:o|a)|[Ss]ou (?:o|a))\\s+(${NOME_PROPRIO})`),
  cidade: new RegExp(`(?:[Mm]oro em|[Ss]ou de|[Ee]stou em|[Mm]oro no|[Mm]oro na)\\s+(${NOME_PROPRIO})`),
  email: /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/,
  cep: /\b(\d{5})-?(\d{3})\b/,
  telefone: /(?:\+?55\s?)?\(?\b(\d{2})\)?\s?(9?\d{4})[-\s]?(\d{4})\b/,
  orcamento: /até\s+R\$\s?(\d[\d.]*(?:,\d{1,2})?)/i,
  cupom: /\b(?:[Cc]upom|CUPOM)\s+([A-Z][A-Z0-9]{3,})\b/,
  cupomConhecido: new RegExp(`\\b(${Object.keys(CUPONS).join("|")})\\b`, "i"),
  pedeHumano: /\b(atendente|humano|pessoa de verdade|falar com algu[eé]m|falar com uma pessoa)\b/i,
  querComprar: /\b(fechar|comprar|finalizar|pagar|pagamento|pix|boleto|parcel\w*|link de pagamento)\b/i,
};

const REGIOES_CEP = ["SP", "SP", "RJ ou ES", "MG", "BA ou SE", "PE, AL, PB ou RN", "Norte e Nordeste", "Centro-Oeste, TO ou RO", "PR ou SC", "RS"];

function cupomCitado(texto) {
  return (texto.match(PADROES.cupomConhecido)?.[1] || texto.match(PADROES.cupom)?.[1])?.toUpperCase();
}

function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

function produtosCitados(texto) {
  const t = normalizar(texto);
  return CATALOGO.filter((p) => p.termos.some((termo) => t.includes(normalizar(termo)))).map((p) => p.sku);
}

/* Lê as mensagens do cliente e devolve o que ele contou, com o horário em que contou. */
function extrairInformacoes(cliente) {
  const achados = new Map();
  const guardar = (campo, rotulo, valor, ts) => achados.set(campo, { campo, rotulo, valor, ts });
  const produtos = new Map();

  for (const m of cliente.mensagens) {
    if (m.de !== "cliente") continue;
    const t = m.texto;
    let r;
    if ((r = t.match(PADROES.nome))) guardar("nome", "Nome", r[1], m.ts);
    if ((r = t.match(PADROES.email))) guardar("email", "E-mail", r[0], m.ts);
    if ((r = t.match(PADROES.cep))) {
      const cep = `${r[1]}-${r[2]}`;
      guardar("cep", "CEP", `${cep} · ${REGIOES_CEP[Number(r[1][0])]}`, m.ts);
    }
    if ((r = t.match(PADROES.telefone)) && !PADROES.cep.test(r[0])) guardar("telefone", "Telefone", `(${r[1]}) ${r[2]}-${r[3]}`, m.ts);
    if ((r = t.match(PADROES.cidade))) guardar("cidade", "Cidade", r[1], m.ts);
    if ((r = t.match(PADROES.orcamento))) guardar("orcamento", "Orçamento", `até R$ ${r[1]}`, m.ts);
    const codigo = cupomCitado(t);
    if (codigo) {
      guardar("cupom", "Cupom", CUPONS[codigo] ? codigo : `${codigo} (não existe)`, m.ts);
    }
    for (const sku of produtosCitados(t)) if (!produtos.has(sku)) produtos.set(sku, m.ts);
    if (/primeira compra/i.test(t)) guardar("primeira", "Histórico", "Disse que é a primeira compra", m.ts);
    if (/home office|trabalho de casa|trabalhar de casa/i.test(t)) guardar("contexto", "Contexto", "Trabalha em home office", m.ts);
    if (/presente/i.test(t)) guardar("contexto", "Contexto", "Procura um presente", m.ts);
    if (/empresa|cnpj/i.test(t)) guardar("empresa", "Nota fiscal", "Quer comprar no nome da empresa", m.ts);
  }

  const lista = [...achados.values()];
  for (const [sku, ts] of produtos) lista.push({ campo: `produto-${sku}`, rotulo: "Interesse", valor: produtoPorSku(sku).nome, ts, sku });
  return lista.sort((a, b) => a.ts - b.ts);
}

/* Atualiza o cadastro e o funil com o que o cliente acabou de contar. */
function aplicarInformacoes(cliente) {
  const contou = extrairInformacoes(cliente);
  for (const info of contou) {
    if (info.campo === "nome" && cliente.anonimo) {
      const [primeiro, ...resto] = info.valor.split(/\s+/);
      cliente.nome = primeiro;
      cliente.sobrenome = resto.join(" ");
      cliente.anonimo = false;
    }
    if (info.campo === "email" && !cliente.email) cliente.email = info.valor;
    if (info.campo === "telefone" && !cliente.telefone) cliente.telefone = info.valor;
    if (info.campo === "cidade" && !cliente.cidade) cliente.cidade = info.valor;
    if (info.sku && !cliente.interesses.includes(info.sku)) cliente.interesses.push(info.sku);
  }
  return contou;
}

function avancarEtapa(cliente, etapaId) {
  if (cliente.etapa === "venda") return;
  if (indiceEtapa(etapaId) > indiceEtapa(cliente.etapa)) cliente.etapa = etapaId;
}

/* Chamado a cada mensagem nova do cliente: atualiza cadastro, funil e fila. Devolve true se ele pediu um humano. */
function analisarMensagemDoCliente(cliente, texto) {
  const contou = aplicarInformacoes(cliente);
  const campos = new Set(contou.map((i) => i.campo));
  if (cliente.interesses.length) avancarEtapa(cliente, "interessado");
  if (cliente.interesses.length && (campos.has("cep") || campos.has("cupom"))) avancarEtapa(cliente, "carrinho");
  if (cliente.interesses.length && PADROES.querComprar.test(texto)) avancarEtapa(cliente, "pagamento");
  return PADROES.pedeHumano.test(texto);
}

/* ---------- Estado e persistência ---------- */

const estado = {
  clientes: [],
  ativoId: null,
  filtro: "todas",
  busca: "",
  modoEnvio: "cliente",
  app: "chats",
  janelaAberta: true,
  maximizada: false,
  api: { estado: "verificando" },
  digitando: new Set(),
};

function novaSessao(id) {
  return `${id}-${Math.random().toString(36).slice(2, 10)}`;
}

function clientesIniciais() {
  const agora = Date.now();
  return CLIENTES_INICIAIS.map((base) => {
    const cliente = structuredClone(base);
    cliente.mensagens = cliente.mensagens.map(({ min, ...m }) => ({ ...m, ts: agora - min * 60000 }));
    cliente.sessao = novaSessao(cliente.id);
    return cliente;
  });
}

function carregarClientes() {
  try {
    const salvo = JSON.parse(localStorage.getItem(CHAVE_ARMAZENAMENTO));
    if (salvo?.versao === VERSAO_DADOS && Array.isArray(salvo.clientes)) return salvo.clientes;
  } catch {
    /* armazenamento indisponível ou corrompido: recomeça com os dados de demonstração */
  }
  return clientesIniciais();
}

function salvar() {
  try {
    localStorage.setItem(CHAVE_ARMAZENAMENTO, JSON.stringify({ versao: VERSAO_DADOS, clientes: estado.clientes }));
  } catch {
    /* sem armazenamento (modo privado): o painel continua funcionando sem guardar */
  }
}

const clientePorId = (id) => estado.clientes.find((c) => c.id === id);
const clienteAtivo = () => clientePorId(estado.ativoId);
const ultimaMensagem = (cliente) => cliente.mensagens[cliente.mensagens.length - 1];

function conversasDoAtendente(id) {
  return estado.clientes.filter((c) => c.modo === "humano" && c.atendente === id);
}

/* ---------- Servidor ---------- */

const API_BASE = (window.AURORA_CONFIG?.api || "").replace(/\/+$/, "");
const API_REMOTA = Boolean(API_BASE);
const CHAVE_CODIGO = "aurora-codigo";

function codigoSalvo() {
  try {
    return localStorage.getItem(CHAVE_CODIGO) || "";
  } catch {
    return "";
  }
}

function salvarCodigo(codigo) {
  try {
    if (codigo) localStorage.setItem(CHAVE_CODIGO, codigo);
    else localStorage.removeItem(CHAVE_CODIGO);
  } catch {
    /* sem armazenamento: o código vale só nesta página */
  }
}

function cabecalhosApi(extra = {}) {
  const codigo = codigoSalvo();
  return codigo ? { ...extra, "X-Codigo-Acesso": codigo } : extra;
}

async function buscarJson(caminho, opcoes = {}, tempoMs = 8000) {
  const controle = new AbortController();
  const timer = setTimeout(() => controle.abort(), tempoMs);
  try {
    const resposta = await fetch(API_BASE + caminho, { ...opcoes, signal: controle.signal });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
      const erro = new Error(dados.erro || `Erro ${resposta.status}`);
      erro.status = resposta.status;
      throw erro;
    }
    return dados;
  } finally {
    clearTimeout(timer);
  }
}

/* Com o servidor acordando, a mensagem vai mesmo assim: o próprio pedido termina de acordá-lo. */
const iaDisponivel = () => ["conectada", "acordando"].includes(estado.api.estado);

async function verificarApi() {
  if (location.protocol === "file:" && !API_REMOTA) {
    estado.api = { estado: "demo" };
    return;
  }
  try {
    const status = await buscarJson("/api/status", { headers: cabecalhosApi() }, 8000);
    const info = { modelo: status.modelo, provedor: status.provedor };
    if (!status.pronto) estado.api = { estado: "indisponivel", erro: status.erro };
    else if (status.exige_codigo && !status.codigo_ok) estado.api = { estado: "codigo", ...info };
    else estado.api = { estado: "conectada", ...info };
  } catch (erro) {
    // Um backend remoto que não respondeu a tempo está, quase sempre, dormindo (plano grátis do Render).
    estado.api = API_REMOTA && erro.name === "AbortError" ? { estado: "acordando" } : { estado: "demo" };
  }
}

async function perguntarIa(cliente, texto) {
  // O histórico só é usado pelo servidor quando a sessão ainda não existe (por exemplo, após reiniciá-lo).
  const historico = cliente.mensagens
    .slice(0, -1)
    .filter((m) => m.de !== "sistema")
    .slice(-20)
    .map((m) => ({ de: m.de === "cliente" ? "cliente" : "loja", texto: m.texto.slice(0, 2000) }));
  const resposta = await buscarJson(
    "/api/chat",
    {
      method: "POST",
      headers: cabecalhosApi({ "Content-Type": "application/json" }),
      body: JSON.stringify({ sessao: cliente.sessao, mensagem: texto, historico }),
    },
    240000,
  );
  if (estado.api.estado === "acordando") reverificarIa();
  return resposta;
}

/* Texto do erro para mostrar na conversa. Um código recusado também reabre o pedido de código. */
function explicarErroDaIa(erro) {
  if (erro.status === 401) {
    salvarCodigo("");
    estado.api = { ...estado.api, estado: "codigo" };
    atualizarStatusIa();
    pedirCodigo();
    return "o código de acesso não confere";
  }
  if (erro.name === "AbortError") return "a resposta demorou demais";
  return erro.message;
}

/* Respostas do modo demonstração, usadas quando o servidor ou o modelo não estão disponíveis. */
function respostaDemo(cliente, texto) {
  const t = normalizar(texto);
  const partes = [];
  for (const sku of produtosCitados(texto)) {
    const p = produtoPorSku(sku);
    partes.push(p.estoque > 0
      ? `O ${p.nome} (${p.sku}) custa ${moeda(p.preco)} e tem ${p.estoque} unidades em estoque.`
      : `O ${p.nome} (${p.sku}) está esgotado no momento.`);
  }
  const cupom = cupomCitado(texto);
  if (cupom) partes.push(CUPONS[cupom] ? `O cupom ${cupom} dá ${CUPONS[cupom]}.` : `Não encontrei o cupom ${cupom}.`);
  if (PADROES.cep.test(texto) || t.includes("frete")) {
    partes.push("O frete é grátis a partir de R$ 299,00 em pedidos de até 10 kg. Com o servidor conectado, eu calculo o valor exato para o seu CEP.");
  }
  if (/troca|devolv|desist|arrepend/.test(t)) {
    partes.push("Você pode desistir da compra em até 7 dias corridos após o recebimento, e a loja paga o frete de devolução [trocas_e_devolucoes.md].");
  }
  if (/garantia|defeito|quebr/.test(t)) {
    partes.push("Todos os produtos têm 90 dias de garantia legal e mais 12 meses de garantia do fabricante [garantia.md].");
  }
  if (/pix|cartao|parcel|boleto|pagamento|pagar/.test(t)) {
    partes.push("No Pix você ganha 5% de desconto, e no cartão parcela em até 10x sem juros [pagamentos_e_cupons.md].");
  }
  if (!partes.length) {
    const nome = cliente.anonimo ? "" : `, ${cliente.nome}`;
    partes.push(`Oi${nome}! Sou a Lia, assistente da Loja Aurora. Posso ajudar com produtos, frete, cupons, trocas e garantia.`);
  }
  return partes.join(" ");
}

/* ---------- Dica flutuante (gráficos) ---------- */

function mostrarDica(alvo, html) {
  const dica = $("#dica");
  dica.innerHTML = html;
  dica.hidden = false;
  const caixa = alvo.getBoundingClientRect();
  const largura = dica.offsetWidth;
  const esquerda = Math.min(Math.max(8, caixa.left + caixa.width / 2 - largura / 2), innerWidth - largura - 8);
  const topo = caixa.top - dica.offsetHeight - 10;
  dica.style.left = `${esquerda}px`;
  dica.style.top = `${topo < 8 ? caixa.bottom + 10 : topo}px`;
}

function esconderDica() {
  $("#dica").hidden = true;
}

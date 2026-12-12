/* App Lia: conversa direta com o agente da loja, para a equipe tirar dúvidas e testar respostas. */
"use strict";

const CHAVE_LIA = "aurora-painel-lia";
const ID_LIA = "lia-direto";

const SUGESTOES_LIA = [
  "Quais cupons estão valendo?",
  "Quanto fica o teclado mecânico com frete para o CEP 01310-100?",
  "Tem fone com cancelamento de ruído em estoque?",
  "Como funciona a garantia Aurora+?",
  "Monta um carrinho com o monitor e a cadeira para o CEP 22041-001 com o cupom AURORA50",
];

const AVATAR_LIA = `<span class="avatar avatar--lia" aria-hidden="true">${ICONES.ia}</span>`;

function conversaLiaNova() {
  return { id: ID_LIA, sessao: novaSessao(ID_LIA), anonimo: true, mensagens: [] };
}

function carregarLia() {
  try {
    const salvo = JSON.parse(localStorage.getItem(CHAVE_LIA));
    if (salvo?.id === ID_LIA && Array.isArray(salvo.mensagens)) return salvo;
  } catch {
    /* sem armazenamento: começa do zero */
  }
  return conversaLiaNova();
}

function salvarLia() {
  try {
    localStorage.setItem(CHAVE_LIA, JSON.stringify(estado.lia));
  } catch {
    /* sem armazenamento (modo privado): a conversa vale só até fechar a página */
  }
}

function statusLia() {
  if (estado.digitando.has(ID_LIA)) return "digitando…";
  const { api } = estado;
  if (api.estado === "conectada") return `Agente da Loja Aurora · ${api.modelo}`;
  if (api.estado === "verificando") return "Conectando ao agente…";
  if (api.estado === "acordando") return "Acordando o servidor… a primeira resposta pode levar um minuto";
  if (api.estado === "codigo") return "Modo demonstração · digite o código de acesso para falar com o agente";
  if (API_REMOTA) return "Modo demonstração · o servidor do agente não respondeu";
  return "Modo demonstração · rode python servidor.py para falar com o agente";
}

function boasVindasLia() {
  return `
    <div class="lia__boas-vindas">
      <span class="avatar avatar--lia avatar--grande" aria-hidden="true">${ICONES.ia}</span>
      <h3>Oi! Eu sou a Lia</h3>
      <p>Sou o agente da Loja Aurora. Consulto catálogo, estoque, frete, cupons e políticas com as mesmas
        ferramentas que uso para atender os clientes. Pergunte o que quiser.</p>
      <div class="lia__sugestoes">
        ${SUGESTOES_LIA.map((s) => `<button type="button" data-sugestao="${esc(s)}">${esc(s)}</button>`).join("")}
      </div>
    </div>`;
}

function renderizarLia({ rolar = false } = {}) {
  const area = $("#lia-mensagens");
  const pertoDoFim = area.scrollHeight - area.scrollTop - area.clientHeight < 120;
  const conversa = estado.lia;
  area.innerHTML = conversa.mensagens.length || estado.digitando.has(ID_LIA)
    ? renderizarMensagens(conversa, { perspectiva: "usuario" })
    : boasVindasLia();
  if (rolar || pertoDoFim) area.scrollTop = area.scrollHeight;

  const status = $("#lia-status");
  status.textContent = statusLia();
  status.classList.toggle("conversa__status--digitando", estado.digitando.has(ID_LIA));
  $("#lia-nova").hidden = !conversa.mensagens.length;
}

async function perguntarLia(texto) {
  const conversa = estado.lia;
  if (estado.digitando.has(ID_LIA)) return;
  conversa.mensagens.push({ de: "cliente", texto, ts: Date.now() });
  estado.digitando.add(ID_LIA);
  salvarLia();
  renderizarLia({ rolar: true });
  try {
    if (iaDisponivel()) {
      const { resposta, ferramentas } = await perguntarIa(conversa, texto);
      conversa.mensagens.push({ de: "ia", texto: resposta, ferramentas, ts: Date.now() });
    } else {
      await espera(600 + Math.random() * 600);
      conversa.mensagens.push({ de: "ia", texto: respostaDemo(conversa, texto), demo: true, ts: Date.now() });
    }
  } catch (erro) {
    conversa.mensagens.push({ de: "sistema", texto: `A Lia não respondeu: ${explicarErroDaIa(erro)}`, erro: true, ts: Date.now() });
  } finally {
    estado.digitando.delete(ID_LIA);
    salvarLia();
    if (estado.app === "lia") renderizarLia();
  }
}

function novaConversaLia() {
  estado.lia = conversaLiaNova();
  estado.digitando.delete(ID_LIA);
  salvarLia();
}

function iniciarLia() {
  estado.lia = carregarLia();
  $("#app-lia").innerHTML = `
    <section class="conversa lia" aria-label="Conversa com a Lia">
      <header class="conversa__topo lia__topo">
        <div class="conversa__contato lia__contato">
          ${AVATAR_LIA}
          <span class="conversa__texto">
            <strong>Lia</strong>
            <span id="lia-status"></span>
          </span>
        </div>
        <button class="botao-texto" id="lia-nova" type="button">Nova conversa</button>
      </header>
      <div class="mensagens lia__mensagens" id="lia-mensagens" aria-live="polite"></div>
      <form class="compositor lia__compositor" id="lia-compositor" autocomplete="off">
        <div class="compositor__linha">
          <textarea id="lia-campo" rows="1" placeholder="Pergunte à Lia…" aria-label="Mensagem para a Lia"></textarea>
          <button class="compositor__enviar" type="submit" aria-label="Enviar">
            <svg viewBox="0 0 24 24"><path d="M12 19V6m0 0-5.5 5.5M12 6l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </div>
      </form>
    </section>`;

  const campo = $("#lia-campo");
  const ajustar = () => {
    campo.style.height = "auto";
    campo.style.height = `${Math.min(campo.scrollHeight, 132)}px`;
  };
  campo.addEventListener("input", ajustar);
  campo.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      $("#lia-compositor").requestSubmit();
    }
  });
  $("#lia-compositor").addEventListener("submit", (e) => {
    e.preventDefault();
    const texto = campo.value.trim();
    if (!texto || estado.digitando.has(ID_LIA)) return;
    campo.value = "";
    ajustar();
    perguntarLia(texto);
  });
  $("#lia-mensagens").addEventListener("click", (e) => {
    const sugestao = e.target.closest("[data-sugestao]");
    if (sugestao) perguntarLia(sugestao.dataset.sugestao);
  });
  $("#lia-nova").addEventListener("click", () => {
    novaConversaLia();
    renderizarLia();
    campo.focus();
  });
}

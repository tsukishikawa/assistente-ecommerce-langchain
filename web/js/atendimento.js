/* App Atendimento: a equipe humana, seus indicadores do dia, a fila e o detalhe de cada atendente. */
"use strict";

const estadoAtendimento = { tabela: false, aberto: null };

const STATUS = {
  online: { rotulo: "Online", icone: '<svg viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4" fill="currentColor"/></svg>' },
  pausa: { rotulo: "Em pausa", icone: '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.5" y="2" width="2.4" height="8" rx="1" fill="currentColor"/><rect x="7.1" y="2" width="2.4" height="8" rx="1" fill="currentColor"/></svg>' },
  offline: { rotulo: "Offline", icone: '<svg viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="3.6" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>' },
};

const decimal = (n) => n.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function seloStatus(status) {
  return `<span class="status status--${status}">${STATUS[status].icone}${STATUS[status].rotulo}</span>`;
}

function resumoEquipe() {
  const resolvidos = ATENDENTES.reduce((s, a) => s + a.resolvidosHoje, 0);
  const media = (campo) => ATENDENTES.reduce((s, a) => s + a[campo] * a.resolvidosHoje, 0) / resolvidos;
  return {
    resolvidos,
    agora: estado.clientes.filter((c) => c.modo === "humano").length,
    fila: estado.clientes.filter((c) => c.modo === "fila"),
    tmr: Math.round(media("tmrSeg")),
    csat: media("csat"),
    vendas: ATENDENTES.reduce((s, a) => s + a.vendasHoje, 0),
    online: ATENDENTES.filter((a) => a.status === "online").length,
    porHora: HORAS_EQUIPE.map((_, i) => ATENDENTES.reduce((s, a) => s + a.porHora[i], 0)),
  };
}

/* Valor de topo "redondo" para o eixo: 8 -> 10, 13 -> 15, 42 -> 50. */
function topoDoEixo(maximo) {
  const passoBruto = Math.max(1, maximo) / 2;
  const ordem = 10 ** Math.floor(Math.log10(passoBruto));
  const passo = [1, 2, 2.5, 5, 10].map((f) => f * ordem).find((p) => p >= passoBruto);
  return { topo: passo * Math.ceil(maximo / passo) || passo, passo };
}

function graficoColunas(valores, { rotulo, compacto = false }) {
  const maximo = Math.max(...valores);
  const { topo, passo } = topoDoEixo(maximo);
  const marcas = [];
  for (let v = 0; v <= topo; v += passo) marcas.push(v);
  const pico = valores.indexOf(maximo);
  return `
    <div class="colunas ${compacto ? "colunas--compacto" : ""}" role="img" aria-label="${esc(rotulo)}">
      <div class="colunas__eixo">${marcas.reverse().map((m) => `<span style="bottom:${(m / topo) * 100}%">${m}</span>`).join("")}</div>
      <div class="colunas__area">
        ${marcas.map((m) => `<i class="colunas__grade" style="bottom:${(m / topo) * 100}%"></i>`).join("")}
        ${valores.map((v, i) => `
          <div class="colunas__slot" tabindex="0" data-dica="<strong>${HORAS_EQUIPE[i]}h às ${HORAS_EQUIPE[i] + 1}h</strong><br>${v} ${v === 1 ? "atendimento" : "atendimentos"}">
            <span class="colunas__barra" style="height:${(v / topo) * 100}%">${i === pico && v ? `<b>${v}</b>` : ""}</span>
            <span class="colunas__x">${HORAS_EQUIPE[i]}h</span>
          </div>`).join("")}
      </div>
    </div>`;
}

function tabelaHoras(valores) {
  return `
    <table class="tabela-horas">
      <thead><tr><th>Hora</th>${HORAS_EQUIPE.map((h) => `<th>${h}h</th>`).join("")}</tr></thead>
      <tbody><tr><th>Atendimentos</th>${valores.map((v) => `<td>${v}</td>`).join("")}</tr></tbody>
    </table>`;
}

function medidorCarga(ativos, capacidade) {
  const fracao = Math.min(1, ativos / capacidade);
  const nivel = fracao >= 1 ? "cheio" : fracao >= 0.7 ? "alto" : "ok";
  return `<span class="carga carga--${nivel}" role="meter" aria-valuemin="0" aria-valuemax="${capacidade}" aria-valuenow="${ativos}" aria-label="${ativos} de ${capacidade} conversas"><i style="width:${fracao * 100}%"></i></span>`;
}

function linhaAtendente(a) {
  const ativos = conversasDoAtendente(a.id).length;
  return `
    <li>
      <button type="button" class="atendente" data-atendente="${a.id}">
        <span class="atendente__avatar">${avatarHtml(a.id, a.nome)}<i class="ponto-status ponto-status--${a.status}" aria-hidden="true"></i></span>
        <span class="atendente__corpo">
          <span class="atendente__linha"><strong>${esc(a.nome)}${a.id === OPERADORA_ID ? ' <span class="sutil">(você)</span>' : ""}</strong>${seloStatus(a.status)}</span>
          <span class="atendente__cargo">${esc(a.cargo)}</span>
          <span class="atendente__numeros">
            <span class="atendente__carga">${medidorCarga(ativos, a.capacidade)}<small>${ativos}/${a.capacidade} ativas</small></span>
            <span><b>${a.resolvidosHoje}</b><small>resolvidos</small></span>
            <span><b>${duracao(a.tmrSeg)}</b><small>1ª resposta</small></span>
            <span><b>${decimal(a.csat)}</b><small>CSAT</small></span>
          </span>
        </span>
      </button>
    </li>`;
}

function detalheAtendente(a) {
  const conversas = conversasDoAtendente(a.id);
  return `
    <div class="folha" role="dialog" aria-modal="true" aria-label="${esc(a.nome)}">
      <div class="folha__fundo" data-acao="fechar-folha"></div>
      <div class="folha__cartao">
        <header class="folha__topo">
          <span class="atendente__avatar">${avatarHtml(a.id, a.nome, "avatar--grande")}<i class="ponto-status ponto-status--${a.status}" aria-hidden="true"></i></span>
          <div>
            <h3>${esc(a.nome)}</h3>
            <p>${esc(a.cargo)} · ${seloStatus(a.status)}</p>
          </div>
          <button class="botao-icone" type="button" data-acao="fechar-folha" aria-label="Fechar">${ICONES.fechar}</button>
        </header>
        <div class="folha__rolagem">
          <div class="indicadores indicadores--folha">
            ${blocoIndicador("Ativas agora", `${conversas.length}/${a.capacidade}`, "conversas abertas")}
            ${blocoIndicador("Resolvidos hoje", a.resolvidosHoje, "atendimentos")}
            ${blocoIndicador("1ª resposta", duracao(a.tmrSeg), "tempo médio")}
            ${blocoIndicador("CSAT", `${decimal(a.csat)} / 5`, "satisfação média")}
            ${blocoIndicador("Conversão", porcentagem(a.conversao), "atendimentos com venda")}
            ${blocoIndicador("Vendas hoje", moedaCurta(a.vendasHoje), "atribuídas")}
          </div>
          <section class="painel-grafico">
            <div class="painel-grafico__titulo"><h3>Atendimentos por hora</h3><span>hoje</span></div>
            ${graficoColunas(a.porHora, { rotulo: `Atendimentos de ${a.nome} por hora`, compacto: true })}
          </section>
          <section class="painel-grafico">
            <div class="painel-grafico__titulo"><h3>Conversas abertas</h3><span>${conversas.length}</span></div>
            ${conversas.length
              ? `<ul class="mini-conversas">${conversas.map((c) => `
                  <li><button type="button" data-abrir-conversa="${c.id}">
                    ${avatarHtml(c.id, nomeCompleto(c), "avatar--pequeno")}
                    <span><strong>${esc(nomeCompleto(c))}</strong><small>${esc(ultimaMensagem(c).texto)}</small></span>
                    <time>${quando(ultimaMensagem(c).ts)}</time>
                  </button></li>`).join("")}</ul>`
              : '<p class="sutil">Nenhuma conversa aberta agora.</p>'}
          </section>
        </div>
      </div>
    </div>`;
}

function renderizarAtendimento() {
  const raiz = $("#app-atendimento");
  const r = resumoEquipe();
  const iaHoje = IA_RESOLVIDAS_HOJE + estado.clientes.filter((c) => c.modo === "ia").length;
  const totalHoje = iaHoje + r.resolvidos;
  const fracaoIa = iaHoje / totalHoje;
  const fila = [...r.fila].sort((a, b) => ultimaMensagem(a).ts - ultimaMensagem(b).ts);
  const atendenteAberto = atendentePorId(estadoAtendimento.aberto);

  raiz.innerHTML = `
    <div class="atendimento">
      <header class="cabecalho-app">
        <div>
          <h2 class="titulo-grande">Atendimento</h2>
          <p class="cabecalho-app__sub">Equipe humana · ${r.online} de ${ATENDENTES.length} online · métricas do dia são de demonstração</p>
        </div>
      </header>

      <div class="indicadores indicadores--equipe">
        ${blocoIndicador("Em atendimento agora", r.agora, `${r.fila.length} na fila`)}
        ${blocoIndicador("Resolvidos hoje", r.resolvidos, "pela equipe humana")}
        ${blocoIndicador("1ª resposta", duracao(r.tmr), "tempo médio")}
        ${blocoIndicador("Satisfação", `${decimal(r.csat)} / 5`, "CSAT médio")}
        ${blocoIndicador("Vendas da equipe", moedaCurta(r.vendas), "hoje")}
      </div>

      <div class="atendimento__grade">
        <div class="atendimento__coluna">
          <section class="painel-grafico">
            <div class="painel-grafico__titulo"><h3>Quem atendeu hoje</h3><span>${totalHoje} conversas</span></div>
            <div class="segmentos" role="img" aria-label="IA: ${iaHoje} (${porcentagem(fracaoIa)}); equipe humana: ${r.resolvidos} (${porcentagem(1 - fracaoIa)})">
              <i class="segmentos__ia" style="flex:${iaHoje}" data-dica="<strong>Lia (IA)</strong><br>${iaHoje} conversas · ${porcentagem(fracaoIa)}"></i>
              <i class="segmentos__humano" style="flex:${r.resolvidos}" data-dica="<strong>Equipe humana</strong><br>${r.resolvidos} conversas · ${porcentagem(1 - fracaoIa)}"></i>
            </div>
            <div class="legenda">
              <span><i class="legenda__ia"></i>Lia (IA) <b>${iaHoje}</b> <span class="sutil">${porcentagem(fracaoIa)}</span></span>
              <span><i class="legenda__humano"></i>Equipe humana <b>${r.resolvidos}</b> <span class="sutil">${porcentagem(1 - fracaoIa)}</span></span>
            </div>
          </section>

          <section class="painel-grafico painel-grafico--cresce">
            <div class="painel-grafico__titulo">
              <h3>Atendimentos humanos por hora</h3>
              <button type="button" class="botao-texto" data-acao="alternar-tabela">${estadoAtendimento.tabela ? "Ver gráfico" : "Ver tabela"}</button>
            </div>
            ${estadoAtendimento.tabela ? tabelaHoras(r.porHora) : graficoColunas(r.porHora, { rotulo: "Atendimentos humanos por hora, hoje" })}
          </section>
        </div>

        <div class="atendimento__coluna">
          <section class="painel-grafico fila ${fila.length ? "fila--com-clientes" : ""}">
            <div class="painel-grafico__titulo"><h3>Fila</h3><span>${fila.length ? `${fila.length} aguardando` : "ninguém aguardando"}</span></div>
            ${fila.length ? `<ul class="mini-conversas">${fila.map((c) => `
              <li><div class="mini-conversas__linha">
                ${avatarHtml(c.id, nomeCompleto(c), "avatar--pequeno")}
                <span><strong>${esc(nomeCompleto(c))}</strong><small>esperando há ${Math.max(1, Math.round((Date.now() - (c.mensagens.findLast((m) => m.de !== "cliente")?.ts ?? ultimaMensagem(c).ts)) / 60000))} min</small></span>
                <button type="button" class="botao-pilula" data-atender="${c.id}">Atender</button>
              </div></li>`).join("")}</ul>` : '<p class="sutil">Quando um cliente pedir um atendente, ele aparece aqui.</p>'}
          </section>

          <section class="painel-grafico painel-grafico--cresce equipe">
            <div class="painel-grafico__titulo"><h3>Equipe</h3><span>${ATENDENTES.length} pessoas</span></div>
            <ul class="equipe__lista">${ATENDENTES.map(linhaAtendente).join("")}</ul>
          </section>
        </div>
      </div>
      ${atendenteAberto ? detalheAtendente(atendenteAberto) : ""}
    </div>`;
}

function iniciarAtendimento() {
  const raiz = $("#app-atendimento");

  raiz.addEventListener("click", (e) => {
    const alvo = e.target.closest("[data-acao], [data-atendente], [data-atender], [data-abrir-conversa]");
    if (!alvo) return;
    if (alvo.dataset.acao === "alternar-tabela") estadoAtendimento.tabela = !estadoAtendimento.tabela;
    if (alvo.dataset.acao === "fechar-folha") estadoAtendimento.aberto = null;
    if (alvo.dataset.atendente) estadoAtendimento.aberto = alvo.dataset.atendente;
    if (alvo.dataset.atender) {
      const cliente = clientePorId(alvo.dataset.atender);
      assumirConversa(cliente);
      salvar();
      abrirApp("chats");
      abrirConversa(cliente.id);
      return;
    }
    if (alvo.dataset.abrirConversa) {
      estadoAtendimento.aberto = null;
      abrirApp("chats");
      abrirConversa(alvo.dataset.abrirConversa);
      return;
    }
    renderizarAtendimento();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && estadoAtendimento.aberto) {
      estadoAtendimento.aberto = null;
      renderizarAtendimento();
    }
  });

  raiz.addEventListener("pointerover", (e) => {
    const alvo = e.target.closest("[data-dica]");
    if (alvo) mostrarDica(alvo, alvo.dataset.dica);
  });
  raiz.addEventListener("pointerout", (e) => {
    if (e.target.closest("[data-dica]")) esconderDica();
  });
  raiz.addEventListener("focusin", (e) => {
    const alvo = e.target.closest("[data-dica]");
    if (alvo) mostrarDica(alvo, alvo.dataset.dica);
  });
  raiz.addEventListener("focusout", esconderDica);
}

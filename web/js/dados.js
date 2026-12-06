/* Dados de demonstração do painel.
 *
 * O catálogo e os cupons espelham dados/catalogo.json e assistente/ferramentas.py, e as respostas da IA nas
 * conversas de exemplo usam os valores que as ferramentas do agente devolvem de verdade. Os números da equipe
 * humana (atendimentos, tempos, CSAT) são fictícios.
 */

const CATALOGO = [
  { sku: "AUR-001", nome: "Fone Bluetooth Pulse ANC", categoria: "Áudio", preco: 349.9, estoque: 12, termos: ["fone"] },
  { sku: "AUR-002", nome: "Caixa de Som Portátil Breeze", categoria: "Áudio", preco: 229.9, estoque: 0, termos: ["caixa de som", "caixinha"] },
  { sku: "AUR-003", nome: "Teclado Mecânico Vetor TKL", categoria: "Periféricos", preco: 419.0, estoque: 7, termos: ["teclado"] },
  { sku: "AUR-004", nome: "Mouse sem Fio Orbit", categoria: "Periféricos", preco: 129.9, estoque: 25, termos: ["mouse"] },
  { sku: "AUR-005", nome: 'Monitor 27" Horizonte QHD', categoria: "Monitores", preco: 1899.0, estoque: 4, termos: ["monitor"] },
  { sku: "AUR-006", nome: "Webcam Full HD Foco", categoria: "Periféricos", preco: 249.9, estoque: 9, termos: ["webcam", "câmera"] },
  { sku: "AUR-007", nome: "Cadeira Ergonômica Postura Pro", categoria: "Escritório", preco: 1299.0, estoque: 3, termos: ["cadeira"] },
  { sku: "AUR-008", nome: "Luminária de Mesa LED Lume", categoria: "Casa", preco: 159.9, estoque: 15, termos: ["luminária", "luminaria"] },
  { sku: "AUR-009", nome: "Smartwatch Ritmo 2", categoria: "Vestíveis", preco: 799.0, estoque: 6, termos: ["smartwatch", "relógio", "relogio"] },
  { sku: "AUR-010", nome: "Carregador Turbo 65W Volt", categoria: "Acessórios", preco: 189.9, estoque: 30, termos: ["carregador"] },
  { sku: "AUR-011", nome: "Suporte para Notebook Elevo", categoria: "Escritório", preco: 139.9, estoque: 0, termos: ["suporte para notebook", "suporte de notebook"] },
  { sku: "AUR-012", nome: "Hub USB-C 7 em 1 Conecta", categoria: "Acessórios", preco: 279.9, estoque: 11, termos: ["hub", "usb-c"] },
];

const CUPONS = {
  BEMVINDO10: "10% de desconto na primeira compra (máximo de R$ 100,00)",
  AURORA50: "R$ 50,00 de desconto em pedidos a partir de R$ 500,00",
  PERIFERICOS15: "15% de desconto em produtos da categoria Periféricos",
};

const ETAPAS = [
  { id: "novo", nome: "Novo contato" },
  { id: "interessado", nome: "Interessado" },
  { id: "carrinho", nome: "Carrinho" },
  { id: "pagamento", nome: "Pagamento" },
  { id: "venda", nome: "Venda fechada" },
];

/* Quem está usando o painel: as conversas assumidas por um humano ficam com esta atendente. */
const OPERADORA_ID = "camila";

const ATENDENTES = [
  {
    id: "camila", nome: "Camila Rocha", cargo: "Vendas · sênior", status: "online", capacidade: 6,
    resolvidosHoje: 14, tmrSeg: 48, csat: 4.9, conversao: 0.38, vendasHoje: 6840,
    porHora: [0, 2, 3, 2, 1, 2, 2, 1, 1],
  },
  {
    id: "rafael", nome: "Rafael Lima", cargo: "Suporte técnico", status: "online", capacidade: 5,
    resolvidosHoje: 11, tmrSeg: 72, csat: 4.7, conversao: 0.12, vendasHoje: 1290,
    porHora: [1, 1, 2, 2, 1, 1, 1, 1, 1],
  },
  {
    id: "juliana", nome: "Juliana Prado", cargo: "Pós-venda", status: "online", capacidade: 5,
    resolvidosHoje: 9, tmrSeg: 95, csat: 4.6, conversao: 0.08, vendasHoje: 420,
    porHora: [0, 1, 1, 2, 1, 1, 1, 1, 1],
  },
  {
    id: "bruno", nome: "Bruno Tavares", cargo: "Vendas", status: "pausa", capacidade: 6,
    resolvidosHoje: 7, tmrSeg: 130, csat: 4.4, conversao: 0.29, vendasHoje: 3150,
    porHora: [1, 1, 1, 1, 0, 2, 1, 0, 0],
  },
  {
    id: "aline", nome: "Aline Costa", cargo: "Suporte técnico", status: "offline", capacidade: 5,
    resolvidosHoje: 5, tmrSeg: 84, csat: 4.8, conversao: 0.1, vendasHoje: 0,
    porHora: [2, 1, 1, 1, 0, 0, 0, 0, 0],
  },
];

/* Horas cobertas pelo gráfico de atendimentos (porHora de cada atendente segue esta ordem). */
const HORAS_EQUIPE = [8, 9, 10, 11, 12, 13, 14, 15, 16];

/* Conversas que a IA resolveu sozinha hoje, além das abertas no painel. */
const IA_RESOLVIDAS_HOJE = 142;

/* "min" é há quantos minutos a mensagem foi enviada; vira um horário de verdade ao carregar o painel. */
const CLIENTES_INICIAIS = [
  {
    id: "beatriz", nome: "Beatriz", sobrenome: "Andrade", telefone: "(11) 98734-2210", cidade: "São Paulo, SP",
    desde: "2026-11-28", etapa: "carrinho", modo: "ia", tags: ["Periféricos", "Cupom"], interesses: ["AUR-004"],
    pedidos: 0, gasto: 0, naoLidas: 2,
    mensagens: [
      { de: "cliente", min: 26, texto: "Oi! Meu nome é Beatriz Andrade, tô procurando um mouse sem fio até R$ 200" },
      { de: "ia", min: 25, texto: "Oi, Beatriz! Tenho o Mouse sem Fio Orbit (AUR-004) por R$ 129,90, com 25 unidades em estoque. Quer que eu calcule o frete para você?", ferramentas: ["buscar_produtos"] },
      { de: "cliente", min: 9, texto: "Quero sim! Meu CEP é 01310-100 e tenho o cupom PERIFERICOS15" },
      { de: "ia", min: 8, texto: "Com o cupom PERIFERICOS15 o mouse sai por R$ 110,42 (15% de desconto). O frete para o CEP 01310-100 é R$ 14,90, com entrega em 2 a 4 dias úteis. Total: R$ 125,32.", ferramentas: ["aplicar_cupom", "calcular_frete"] },
      { de: "cliente", min: 3, texto: "Perfeito, vou fechar! Dá pra pagar no Pix?" },
    ],
  },
  {
    id: "lucas", nome: "Lucas", sobrenome: "Ferreira", telefone: "(21) 99612-4478", email: "lucas.ferreira@email.com",
    cidade: "Rio de Janeiro, RJ", desde: "2025-06-14", etapa: "pagamento", modo: "humano", atendente: "camila",
    tags: ["Home office", "Ticket alto"], interesses: ["AUR-005", "AUR-007"], pedidos: 2, gasto: 1240.8, naoLidas: 1,
    mensagens: [
      { de: "cliente", min: 64, texto: "Boa tarde! Quero o monitor 27\" e a cadeira ergonômica, com o cupom AURORA50. CEP 22041-001" },
      { de: "ia", min: 63, texto: "Boa tarde, Lucas! Carrinho montado: Monitor 27\" Horizonte QHD (R$ 1.899,00) + Cadeira Ergonômica Postura Pro (R$ 1.299,00). Subtotal R$ 3.198,00, desconto do AURORA50 de R$ 50,00 e frete de R$ 62,90 (2 a 4 dias úteis). Total: R$ 3.210,90.", ferramentas: ["montar_carrinho"] },
      { de: "cliente", min: 40, texto: "Consigo parcelar? Prefiro falar com alguém da equipe" },
      { de: "humano", autor: "camila", min: 38, texto: "Oi, Lucas! Aqui é a Camila 😊 No cartão você parcela em até 10x sem juros: 10x de R$ 321,09. Te mando o link de pagamento?" },
      { de: "cliente", min: 2, texto: "Pode mandar! Meu e-mail é lucas.ferreira@email.com" },
    ],
  },
  {
    id: "fernanda", nome: "Fernanda", sobrenome: "Souza", telefone: "(31) 98821-0034", cidade: "Belo Horizonte, MG",
    desde: "2026-12-06", etapa: "interessado", modo: "ia", tags: ["Áudio"], interesses: ["AUR-001"],
    pedidos: 0, gasto: 0, naoLidas: 0,
    mensagens: [
      { de: "cliente", min: 52, texto: "O fone Pulse tem cancelamento de ruído mesmo? E se eu não gostar, posso devolver?" },
      { de: "ia", min: 51, texto: "Tem sim! O Fone Bluetooth Pulse ANC tem cancelamento ativo de ruído e 30 horas de bateria, por R$ 349,90 (12 em estoque). Se não gostar, você pode desistir da compra em até 7 dias corridos após o recebimento, sem justificar, e a loja paga o frete de devolução [trocas_e_devolucoes.md].", ferramentas: ["consultar_estoque", "consultar_politicas"] },
      { de: "cliente", min: 47, texto: "Ótimo, vou pensar e volto mais tarde 🙂" },
    ],
  },
  {
    id: "rodrigo", nome: "Rodrigo", sobrenome: "Martins", telefone: "(41) 99107-5562", email: "rodrigo.m@email.com",
    cidade: "Curitiba, PR", desde: "2024-03-02", etapa: "venda", modo: "humano", atendente: "rafael",
    tags: ["Garantia", "Cliente recorrente"], interesses: ["AUR-009"], pedidos: 5, gasto: 3420.5, naoLidas: 0,
    mensagens: [
      { de: "cliente", min: 130, texto: "Meu Smartwatch Ritmo 2 parou de carregar, comprei faz 2 meses" },
      { de: "ia", min: 129, texto: "Sinto muito, Rodrigo! Como o defeito apareceu em até 90 dias do recebimento, ele está na garantia legal: a loja troca por um produto igual ou, sem estoque, faz o reembolso integral [trocas_e_devolucoes.md]. Vou passar para o suporte técnico abrir a troca.", ferramentas: ["consultar_politicas"] },
      { de: "humano", autor: "rafael", min: 112, texto: "Oi, Rodrigo, aqui é o Rafael do suporte. Já abri a troca: você vai receber o código de postagem por e-mail em até 1 dia útil." },
      { de: "cliente", min: 95, texto: "Valeu, Rafael! Atendimento nota 10" },
    ],
  },
  {
    id: "anaclara", nome: "Ana Clara", sobrenome: "Nogueira", telefone: "(41) 98450-7781", cidade: "Curitiba, PR",
    desde: "2026-12-06", etapa: "novo", modo: "ia", tags: [], interesses: ["AUR-008"], pedidos: 0, gasto: 0, naoLidas: 1,
    mensagens: [
      { de: "cliente", min: 14, texto: "Oi, vocês entregam em Curitiba? Quanto fica o frete da luminária pro CEP 80010-000?" },
      { de: "ia", min: 13, texto: "Entregamos sim! O frete da Luminária de Mesa LED Lume para o CEP 80010-000 é R$ 22,40, com entrega em 3 a 5 dias úteis.", ferramentas: ["calcular_frete"] },
      { de: "cliente", min: 12, texto: "Ah legal, obrigada" },
    ],
  },
  {
    id: "pedro", nome: "Pedro Henrique", sobrenome: "Alves", telefone: "(31) 99230-6615", cidade: "Belo Horizonte, MG",
    desde: "2025-09-21", etapa: "venda", modo: "ia", tags: ["Acessórios"], interesses: ["AUR-012"], pedidos: 3, gasto: 1127.4, naoLidas: 0,
    mensagens: [
      { de: "cliente", min: 190, texto: "Quero o hub USB-C e o suporte para notebook, CEP 30140-071" },
      { de: "ia", min: 189, texto: "O Suporte para Notebook Elevo (AUR-011) está esgotado no momento 😕 O Hub USB-C 7 em 1 Conecta está disponível por R$ 279,90, com frete de R$ 14,90 (2 a 4 dias úteis). Total: R$ 294,80. Quer seguir só com o hub?", ferramentas: ["montar_carrinho", "calcular_frete"] },
      { de: "cliente", min: 180, texto: "Pode ser, já paguei no Pix. Obrigado!" },
    ],
  },
  {
    id: "gabriela", nome: "Gabriela", sobrenome: "Pinheiro", telefone: "(51) 99318-2240", email: "gabi.pinheiro@email.com",
    cidade: "Porto Alegre, RS", desde: "2026-02-10", etapa: "venda", modo: "humano", atendente: "juliana",
    tags: ["Troca"], interesses: ["AUR-003"], pedidos: 1, gasto: 419.0, naoLidas: 0,
    mensagens: [
      { de: "cliente", min: 300, texto: "Quero trocar o teclado Vetor por outra cor, ainda está lacrado" },
      { de: "humano", autor: "juliana", min: 280, texto: "Oi, Gabriela! Produtos lacrados podem ser trocados por outro modelo ou cor em até 30 dias do recebimento. Já gerei a sua solicitação 💜" },
      { de: "cliente", min: 276, texto: "Maravilha, obrigada Juliana!" },
    ],
  },
  {
    id: "thiago", nome: "Thiago", sobrenome: "Ribeiro", telefone: "(11) 97702-8890", email: "thiago.ribeiro@email.com",
    cidade: "São Paulo, SP", desde: "2026-12-05", etapa: "interessado", modo: "ia", tags: ["Home office"], interesses: ["AUR-007"],
    pedidos: 0, gasto: 0, naoLidas: 0,
    mensagens: [
      { de: "cliente", min: 1500, texto: "Trabalho em home office e sinto dor nas costas, o que vocês recomendam?" },
      { de: "ia", min: 1499, texto: "Para a postura, a Cadeira Ergonômica Postura Pro (R$ 1.299,00) é a mais indicada: tem apoio lombar e braços ajustáveis. Quer que eu calcule o frete?", ferramentas: ["buscar_produtos"] },
      { de: "cliente", min: 1490, texto: "Quero sim, CEP 04538-133. Se precisar, meu e-mail é thiago.ribeiro@email.com" },
      { de: "ia", min: 1489, texto: "O frete da cadeira para o CEP 04538-133 é R$ 48,90, com entrega em 2 a 4 dias úteis. Ela pesa 18 kg, por isso não entra no frete grátis.", ferramentas: ["calcular_frete"] },
    ],
  },
  {
    id: "larissa", nome: "Larissa", sobrenome: "Mendes", telefone: "(51) 98123-4409", cidade: "Porto Alegre, RS",
    desde: "2026-12-06", etapa: "carrinho", modo: "fila", tags: ["Primeira compra"], interesses: ["AUR-001", "AUR-010"],
    pedidos: 0, gasto: 0, naoLidas: 3,
    mensagens: [
      { de: "cliente", min: 7, texto: "Oi! Quero o fone Pulse e o carregador Volt com o cupom BEMVINDO10, CEP 90010-150" },
      { de: "ia", min: 6, texto: "Carrinho montado: Fone Bluetooth Pulse ANC (R$ 349,90) + Carregador Turbo 65W Volt (R$ 189,90). Subtotal R$ 539,80, desconto do BEMVINDO10 de R$ 53,98 (válido só na primeira compra) e frete grátis (3 a 5 dias úteis). Total: R$ 485,82.", ferramentas: ["montar_carrinho"] },
      { de: "cliente", min: 5, texto: "Posso falar com um atendente? Quero tirar uma dúvida sobre a nota fiscal" },
      { de: "cliente", min: 4, texto: "Meu CPF tá no nome da minha empresa" },
    ],
  },
];

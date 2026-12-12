/* Endereço do backend (servidor.py) que o painel usa para falar com o agente.
 *
 * Vazio: o painel chama a API no mesmo endereço da página, que é o caso de rodar `python servidor.py`.
 * No GitHub Pages, o workflow .github/workflows/pages.yml reescreve este arquivo com a variável API_URL
 * do repositório, por exemplo "https://aurora-painel-api.onrender.com".
 */
window.AURORA_CONFIG = { api: "" };

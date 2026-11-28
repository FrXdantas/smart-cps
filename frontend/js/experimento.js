// Página Experimento: envia o .zip da saída do executor e mostra as tabelas.

const NOMES = {
  A1_alcancabilidade: "SV-COMP A1 (alcançabilidade)", A2_corrida: "SV-COMP A2 (corrida)",
  B1_assercao_usuario: "DSVerifier B1", B2_propriedade_dsverifier: "DSVerifier B2",
  C_threads: "FreeRTOS", C_corrida: "grbl", C_aritmetica: "CMSIS-DSP",
};
const nome = c => NOMES[c] || c;
const num = (x, casas = 0) => x == null ? "—" : Number(x).toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const esc = s => String(s ?? "").replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));

function duracao(s) {
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : `${m} min`;
}

function tabela(cab, linhas, total) {
  const th = cab.map(c => `<th>${esc(c)}</th>`).join("");
  const tr = l => "<tr>" + l.map(v => `<td>${esc(v)}</td>`).join("") + "</tr>";
  const tot = total ? `<tfoot><tr class="fw-semibold">${total.map(v => `<td>${esc(v)}</td>`).join("")}</tr></tfoot>` : "";
  return `<table class="table table-sm align-middle mb-2"><thead><tr>${th}</tr></thead>
    <tbody>${linhas.map(tr).join("")}</tbody>${tot}</table>`;
}

const soma = (xs, k) => xs.reduce((a, x) => a + (typeof k === "function" ? k(x) : x[k]), 0);

function mostrar(r) {
  document.getElementById("exp-origem").innerHTML = r.origem.length
    ? tabela(["Arquivo", "Revisão", "Início", "Grupos", "Conjuntos"],
        r.origem.map(o => [o.arquivo, o.revisao || "—", (o.inicio || "").slice(0, 16).replace("T", " "),
          (o.bracos || []).join(", "), (o.conjuntos || []).map(nome).join(", ")]))
    : '<p class="small text-muted mb-0">O zip não trouxe meta.json.</p>';

  const d = r.deteccao;
  document.getElementById("exp-deteccao").innerHTML = tabela(
    ["Conjunto", "Programas", "Acertos", "VP", "VN", "FN", "FP", "Inconclusivos", "Tempo total", "Média por programa"],
    d.map(x => [nome(x.conjunto), x.programas, x.acertos, x.TP, x.TN, x.FN, x.FP, x.inconclusivos,
      duracao(x.total_s), num(x.media_s, 1) + " s"]),
    ["Total", soma(d, "programas"), soma(d, "acertos"), soma(d, "TP"), soma(d, "TN"), soma(d, "FN"),
      soma(d, "FP"), soma(d, "inconclusivos"), duracao(soma(d, "total_s")), ""]);

  const p = r.reparo;
  document.getElementById("exp-reparo").innerHTML = tabela(
    ["Conjunto", "Pares", "Reparados B", "Reparados C", "Os dois", "Só B", "Só C", "Nenhum", "Cortados B / C", "Média por alvo B / C"],
    p.map(x => [nome(x.conjunto), x.pares, x.reparados_B, x.reparados_C, x.ambos, x.so_B, x.so_C, x.nenhum,
      `${x.truncados_B} / ${x.truncados_C}`, `${num(x.tempo_B.media_s)} s / ${num(x.tempo_C.media_s)} s`]),
    ["Total", soma(p, "pares"), soma(p, "reparados_B"), soma(p, "reparados_C"), soma(p, "ambos"),
      soma(p, "so_B"), soma(p, "so_C"), soma(p, "nenhum"),
      `${soma(p, "truncados_B")} / ${soma(p, "truncados_C")}`, ""]);

  const e = r.estatistica, h = e.holm || {};
  const linhaMc = (rot, t, chave) => t ? [rot, `${t.so_B + t.so_C} (só B ${t.so_B}, só C ${t.so_C})`,
    num(t.p, 3), `${num(t.odds_ratio, 2)} [${num(t.ic95[0], 2)}; ${num(t.ic95[1], 2)}]`, num(h[chave] ?? 1, 3)] : null;
  const linhas = [
    linhaMc("RQ1: C repara mais que B?", e.RQ1, "RQ1"),
    linhaMc("RQ4: concorrência", e.RQ4_concorrencia, "RQ4_concorrencia"),
    linhaMc("RQ4: ponto fixo", e.RQ4_ponto_fixo, "RQ4_ponto_fixo"),
  ].filter(Boolean);
  if (e.RQ3) linhas.push(["RQ3: A detecta melhor que D?", `${e.RQ3.n} programas`, num(e.RQ3.p, 3),
    `F1 ${num(e.RQ3.f1_pipeline, 3)} × ${num(e.RQ3.f1_llm_puro, 3)}, dif. [${num(e.RQ3.ic95[0], 3)}; ${num(e.RQ3.ic95[1], 3)}]`,
    num(h.RQ3 ?? 1, 3)]);
  document.getElementById("exp-estatistica").innerHTML =
    tabela(["Pergunta", "Pares discordantes / amostra", "p", "Razão de chances [IC 95%] / F1", "p (Holm)"], linhas);

  const l = r.llm_sozinha;
  document.getElementById("sec-llm").classList.toggle("d-none", !l.length);
  if (l.length) document.getElementById("exp-llm").innerHTML = tabela(
    ["Conjunto", "Programas", "VP", "VN", "FN", "FP", "Inconclusivos"],
    l.map(x => [nome(x.conjunto), x.programas, x.TP, x.TN, x.FN, x.FP, x.inconclusivos]),
    ["Total", soma(l, "programas"), soma(l, "TP"), soma(l, "TN"), soma(l, "FN"), soma(l, "FP"), soma(l, "inconclusivos")]);

  document.getElementById("exp-resultado").classList.remove("d-none");
}

document.getElementById("form-exp").addEventListener("submit", async ev => {
  ev.preventDefault();
  const arq = document.getElementById("exp-arquivo").files[0];
  const estado = document.getElementById("exp-estado");
  if (!arq) return;
  const btn = document.getElementById("btn-exp");
  btn.disabled = true;
  estado.textContent = "Analisando " + arq.name + "…";
  try {
    const fd = new FormData();
    fd.append("arquivo", arq);
    const resp = await _fetch("/experimento/analisar", { method: "POST", body: fd });
    const dados = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(dados.detail || ("HTTP " + resp.status));
    mostrar(dados);
    estado.textContent = "Arquivo analisado: " + arq.name;
  } catch (e) {
    estado.textContent = "Erro: " + e.message;
  } finally {
    btn.disabled = false;
  }
});

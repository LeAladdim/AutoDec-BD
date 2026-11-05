"""Dashboard interativo: gênero x raça/cor nas candidaturas (TSE 2020 e 2024).

Rodar localmente:  streamlit run dashboard/app.py
Lê o banco PostgreSQL (Aiven) pela variável DATABASE_URL (.env local ou
Secrets do Streamlit Cloud).
"""
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

st.set_page_config(page_title="Gênero x Raça/Cor nas candidaturas",
                   page_icon="📊", layout="wide")

ORDEM_COR = ["Branca", "Preta", "Parda", "Amarela", "Indígena"]


# ---------------------------------------------------------------- dados
def url_banco() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            url = st.secrets["DATABASE_URL"]
        except Exception:
            st.error("DATABASE_URL não configurada. Veja o README (seção Deploy).")
            st.stop()
    if url.startswith("postgres://"):  # a Aiven entrega "postgres://"
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    return url


@st.cache_data(ttl=900, show_spinner="Carregando dados do banco...")
def carregar():
    eng = create_engine(url_banco())
    cand = pd.read_sql(
        """SELECT f.id_anon, f.ano, f.uf, u.regiao, f.municipio, f.cargo,
                  f.sexo, c.cor, f.idade, f.situacao, f.eleito
           FROM fato_candidatura f
           JOIN dim_uf  u ON u.uf = f.uf
           JOIN dim_cor c ON c.cor_cod = f.cor_cod""", eng)
    trans = pd.read_sql(
        """SELECT t.id_anon, t.uf, u.regiao, t.sexo,
                  ca.cor AS cor_2020, cn.cor AS cor_2024, t.mudou
           FROM fato_transicao t
           JOIN dim_uf  u  ON u.uf = t.uf
           JOIN dim_cor ca ON ca.cor_cod = t.cor_2020
           JOIN dim_cor cn ON cn.cor_cod = t.cor_2024""", eng)
    cand["municipio"] = cand["municipio"].fillna("(não informado)")
    cand["eleito"] = cand["eleito"].astype(bool)
    trans["mudou"] = trans["mudou"].astype(bool)
    return cand, trans


def pct(v: float) -> str:
    return f"{v:.1%}".replace(".", ",")


def num(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


# ---------------------------------------------------------------- filtros
cand, trans = carregar()

st.sidebar.header("Filtros")
anos = st.sidebar.multiselect("Ano", sorted(cand["ano"].unique()),
                              default=sorted(cand["ano"].unique()))
regioes = st.sidebar.multiselect("Região", sorted(cand["regiao"].unique()),
                                 default=sorted(cand["regiao"].unique()))
sexos = st.sidebar.multiselect("Sexo", sorted(cand["sexo"].unique()),
                               default=sorted(cand["sexo"].unique()))
cores = st.sidebar.multiselect("Raça/Cor",
                               [c for c in ORDEM_COR if c in set(cand["cor"])],
                               default=[c for c in ORDEM_COR if c in set(cand["cor"])])

f = cand[cand["ano"].isin(anos) & cand["regiao"].isin(regioes)
         & cand["sexo"].isin(sexos) & cand["cor"].isin(cores)]
t = trans[trans["regiao"].isin(regioes) & trans["sexo"].isin(sexos)
          & trans["cor_2024"].isin(cores)]

st.title("Gênero x Raça/Cor nas candidaturas (2020 e 2024)")
st.caption("Fonte: microdados públicos do TSE (BA, GO, PA, PR e SP). "
           "Nenhum dado pessoal é armazenado: o título de eleitor virou um hash anônimo.")

if f.empty:
    st.warning("Nenhum registro com esses filtros. Amplie a seleção na barra lateral.")
    st.stop()

# ---------------------------------------------------------------- KPIs
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Candidaturas", num(len(f)))
k2.metric("% de mulheres", pct((f["sexo"] == "FEMININO").mean()))
k3.metric("% de pretas e pardas", pct(f["cor"].isin(["Preta", "Parda"]).mean()))
k4.metric("Taxa de eleição", pct(f["eleito"].mean()))
k5.metric("% que mudou de cor (2020→2024)",
          pct(t["mudou"].mean()) if len(t) else "—",
          help="Só candidatos presentes nas duas eleições. Não depende do filtro de Ano.")

aba1, aba2, aba3, aba4 = st.tabs(
    ["Visão geral", "Interseccional", "Drill-down territorial", "Mudança de cor"])

# ---------------------------------------------------------------- aba 1
with aba1:
    c1, c2 = st.columns(2)
    comp = f.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
    c1.subheader("Candidaturas por raça/cor e sexo")
    c1.plotly_chart(px.bar(comp, x="cor", y="candidaturas", color="sexo",
                           category_orders={"cor": ORDEM_COR}),
                    use_container_width=True)
    por_ano = f.groupby(["ano", "sexo"]).size().reset_index(name="candidaturas")
    por_ano["ano"] = por_ano["ano"].astype(str)
    c2.subheader("Evolução por ano e sexo")
    c2.plotly_chart(px.bar(por_ano, x="ano", y="candidaturas", color="sexo",
                           barmode="group"), use_container_width=True)

# ---------------------------------------------------------------- aba 2
with aba2:
    st.subheader("Taxa de eleição por raça/cor e sexo")
    tx = (f.groupby(["cor", "sexo"])["eleito"].mean().reset_index(name="taxa"))
    st.plotly_chart(px.bar(tx, x="cor", y="taxa", color="sexo", barmode="group",
                           category_orders={"cor": ORDEM_COR},
                           labels={"taxa": "Taxa de eleição"}).update_yaxes(tickformat=".0%"),
                    use_container_width=True)

    st.subheader("Idade dos candidatos: média x mediana")
    cc1, cc2 = st.columns(2)
    medida = cc1.radio("Medida", ["Média", "Mediana"], horizontal=True)
    eixo_nome = cc2.radio("Agrupar por", ["Raça/Cor", "Região", "Ano"], horizontal=True)
    eixo = {"Raça/Cor": "cor", "Região": "regiao", "Ano": "ano"}[eixo_nome]
    funcao = "mean" if medida == "Média" else "median"
    g = (f.dropna(subset=["idade"]).groupby([eixo, "sexo"])["idade"]
         .agg(funcao).reset_index())
    if g.empty:
        st.info("Sem dados de idade para os filtros escolhidos.")
    else:
        if eixo == "ano":
            g["ano"] = g["ano"].astype(str)
        fig = px.bar(g, x=eixo, y="idade", color="sexo", barmode="group",
                     labels={"idade": f"{medida} da idade (anos)"})
        if eixo == "cor":
            fig.update_xaxes(categoryorder="array", categoryarray=ORDEM_COR)
        st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------- aba 3
with aba3:
    st.subheader("Do estado ao município")
    por_uf = f.groupby(["uf", "sexo"]).size().reset_index(name="candidaturas")
    st.plotly_chart(px.bar(por_uf, x="uf", y="candidaturas", color="sexo"),
                    use_container_width=True)

    uf_sel = st.selectbox("Escolha um estado para detalhar", sorted(f["uf"].unique()))
    fu = f[f["uf"] == uf_sel]
    top = (fu.groupby("municipio").size().sort_values(ascending=False)
           .head(20).index.tolist())
    mun = (fu[fu["municipio"].isin(top)].groupby(["municipio", "sexo"])
           .size().reset_index(name="candidaturas"))
    st.markdown(f"**{uf_sel}: 20 municípios com mais candidaturas**")
    st.plotly_chart(px.bar(mun, x="municipio", y="candidaturas", color="sexo"),
                    use_container_width=True)

    mun_sel = st.selectbox("Escolha um município para detalhar", top)
    fm = fu[fu["municipio"] == mun_sel]
    det = fm.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
    st.markdown(f"**{mun_sel} ({uf_sel}): raça/cor x sexo**")
    st.plotly_chart(px.bar(det, x="cor", y="candidaturas", color="sexo",
                           category_orders={"cor": ORDEM_COR}),
                    use_container_width=True)

# ---------------------------------------------------------------- aba 4
with aba4:
    if t.empty:
        st.info("Nenhum candidato presente nas duas eleições com esses filtros.")
    else:
        st.subheader("Para onde foram os candidatos (2020 → 2024)")
        ordem = [c for c in ORDEM_COR if c in set(t["cor_2020"]) | set(t["cor_2024"])]
        mat = (pd.crosstab(t["cor_2020"], t["cor_2024"])
               .reindex(index=ordem, columns=ordem, fill_value=0))
        st.plotly_chart(px.imshow(mat, text_auto=True, color_continuous_scale="Oranges",
                                  labels=dict(x="Cor em 2024", y="Cor em 2020",
                                              color="Candidatos")),
                        use_container_width=True)
        st.caption("A diagonal é quem manteve a cor declarada.")

        st.subheader("Maiores trocas, por sexo")
        trocas = (t[t["mudou"]].groupby(["cor_2020", "cor_2024", "sexo"]).size()
                  .unstack(fill_value=0))
        trocas["Total"] = trocas.sum(axis=1)
        trocas = trocas.sort_values("Total", ascending=False).head(10).reset_index()
        trocas = trocas.rename(columns={"cor_2020": "De (2020)", "cor_2024": "Para (2024)"})
        st.dataframe(trocas, use_container_width=True, hide_index=True)

        st.subheader("Taxa de mudança por sexo")
        ts = (t.groupby("sexo")["mudou"].agg(["sum", "count", "mean"]).reset_index())
        ts.columns = ["Sexo", "Mudaram", "Comparáveis", "% que mudou"]
        ts["% que mudou"] = ts["% que mudou"].map(pct)
        st.dataframe(ts, use_container_width=True, hide_index=True)

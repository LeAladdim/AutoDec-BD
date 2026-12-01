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

st.set_page_config(page_title="Mudança de autodeclaração racial", layout="wide")

ORDEM_COR = ["Branca", "Preta", "Parda", "Amarela", "Indígena"]
COR_SEXO = {"FEMININO": "#B03A2E", "MASCULINO": "#2C3E50"}
COR_BARRA = "#2C3E50"
MIN_CANDIDATOS = 30


def pegar_url_banco():
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            url = st.secrets["DATABASE_URL"]
        except Exception:
            st.error("DATABASE_URL não configurada. Veja o README (Passo 3).")
            st.stop()
    return url.replace("postgres://", "postgresql+psycopg://", 1)


@st.cache_data(ttl=900, show_spinner="Carregando dados do banco...")
def carregar_dados():
    engine = create_engine(pegar_url_banco())

    candidaturas = pd.read_sql(
        """SELECT f.ano, f.uf, u.regiao, f.municipio, f.sexo, c.cor
           FROM fato_candidatura f
           JOIN dim_uf u  ON u.uf = f.uf
           JOIN dim_cor c ON c.cor_cod = f.cor_cod""",
        engine,
    )
    candidaturas["municipio"] = candidaturas["municipio"].fillna("(não informado)")

    transicoes = pd.read_sql(
        """SELECT t.uf, u.regiao, f.municipio, t.sexo,
                  c20.cor AS cor_2020, c24.cor AS cor_2024, t.mudou
           FROM fato_transicao t
           JOIN dim_uf u           ON u.uf = t.uf
           JOIN fato_candidatura f ON f.id_anon = t.id_anon AND f.ano = 2024
           JOIN dim_cor c20        ON c20.cor_cod = t.cor_2020
           JOIN dim_cor c24        ON c24.cor_cod = t.cor_2024""",
        engine,
    )
    transicoes["municipio"] = transicoes["municipio"].fillna("(não informado)")
    transicoes["mudou"] = transicoes["mudou"].astype(bool)
    return candidaturas, transicoes


def formatar_pct(valor):
    return f"{valor:.1%}".replace(".", ",")


def formatar_num(valor):
    return f"{valor:,}".replace(",", ".")


def filtro(local, rotulo, coluna, ordem=None):
    opcoes = sorted(candidaturas[coluna].unique())
    if ordem:
        opcoes = [o for o in ordem if o in opcoes]
    return local.multiselect(rotulo, opcoes, default=opcoes, wrap=True)


def mostrar(fig):
    fig.update_layout(
        template="simple_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#222222", size=13),
        margin=dict(l=10, r=10, t=10, b=10),
    )
    fig.update_xaxes(linecolor="#222222")
    fig.update_yaxes(linecolor="#222222", gridcolor="#CCCCCC")
    st.plotly_chart(fig, theme=None)


def barras(dados, x, ordem_x=None):
    fig = px.bar(dados, x=x, y="candidaturas", color="sexo",
                 color_discrete_map=COR_SEXO,
                 category_orders={x: ordem_x} if ordem_x else None)
    if modo == "Percentual":
        fig.update_layout(barnorm="percent")
        fig.update_yaxes(title="% das candidaturas", ticksuffix="%")
    return fig


def mapa_calor(dados):
    matriz = pd.crosstab(dados["cor_2020"], dados["cor_2024"])
    matriz = matriz.reindex(index=ORDEM_COR, columns=ORDEM_COR, fill_value=0)
    return px.imshow(matriz, text_auto=True, color_continuous_scale="Greys",
                     labels={"x": "Cor em 2024", "y": "Cor em 2020", "color": "Candidatos"})


def tabela_trocas(dados):
    return (
        dados[dados["mudou"]]
        .groupby(["cor_2020", "cor_2024"]).size()
        .reset_index(name="candidatos")
        .sort_values("candidatos", ascending=False)
        .head(10)
        .rename(columns={"cor_2020": "De (2020)", "cor_2024": "Para (2024)"})
    )


def barras_taxa(dados, x):
    taxa = dados.groupby(x)["mudou"].mean().reset_index(name="taxa")
    fig = px.bar(taxa, x=x, y="taxa", text_auto=".1%",
                 color_discrete_sequence=[COR_BARRA], labels={"taxa": "% que mudou"})
    fig.update_yaxes(tickformat=".0%")
    return fig


candidaturas, transicoes = carregar_dados()

corpo = st.container()
rodape = st.container()

with rodape:
    st.divider()
    st.subheader("Filtros")
    f1, f2, f3, f4 = st.columns(4)
    anos = filtro(f1, "Ano", "ano")
    regioes = filtro(f2, "Região", "regiao")
    sexos = filtro(f3, "Sexo", "sexo")
    cores = filtro(f4, "Raça/Cor", "cor", ORDEM_COR)
    modo = st.radio("Gráficos de candidaturas", ["Quantidade", "Percentual"], horizontal=True)

cand = candidaturas[
    candidaturas["ano"].isin(anos)
    & candidaturas["regiao"].isin(regioes)
    & candidaturas["sexo"].isin(sexos)
    & candidaturas["cor"].isin(cores)
]
trans = transicoes[
    transicoes["regiao"].isin(regioes)
    & transicoes["sexo"].isin(sexos)
    & transicoes["cor_2024"].isin(cores)
]

with corpo:
    st.title("Mudança de autodeclaração racial (2020 e 2024)")
    st.caption("Fonte: microdados públicos do TSE (BA, GO, PA, PR e SP). "
               "O título de eleitor é armazenado apenas como hash anônimo.")

    if cand.empty:
        st.warning("Nenhum registro com esses filtros. Amplie a seleção nos filtros ao final da página.")
        st.stop()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Candidaturas", formatar_num(len(cand)))
    col2.metric("% de mulheres", formatar_pct((cand["sexo"] == "FEMININO").mean()))
    col3.metric("% de pretas e pardas", formatar_pct(cand["cor"].isin(["Preta", "Parda"]).mean()))
    if trans.empty:
        col4.metric("% que mudou de cor", "-")
    else:
        col4.metric("% que mudou de cor", formatar_pct(trans["mudou"].mean()),
                    help="Considera só candidatos presentes nas duas eleições.")

    aba_geral, aba_mudanca, aba_estado = st.tabs(["Visão geral", "Mudança de cor", "Por estado"])

    with aba_geral:
        esquerda, direita = st.columns(2)

        esquerda.subheader("Candidaturas por raça/cor e sexo")
        por_cor = cand.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
        with esquerda:
            mostrar(barras(por_cor, "cor", ORDEM_COR))

        direita.subheader("Candidaturas por ano e sexo")
        por_ano = cand.groupby(["ano", "sexo"]).size().reset_index(name="candidaturas")
        por_ano["ano"] = por_ano["ano"].astype(str)
        with direita:
            mostrar(barras(por_ano, "ano"))

    with aba_mudanca:
        if trans.empty:
            st.info("Nenhum candidato presente nas duas eleições com esses filtros.")
        else:
            st.subheader("Cor em 2020 x cor em 2024 (a diagonal é quem manteve a cor)")
            mostrar(mapa_calor(trans))

            esquerda, direita = st.columns(2)

            esquerda.subheader("Trocas mais frequentes")
            esquerda.dataframe(tabela_trocas(trans), hide_index=True)

            direita.subheader("% que mudou de cor, por sexo")
            with direita:
                mostrar(barras_taxa(trans, "sexo"))

    with aba_estado:
        esquerda, direita = st.columns(2)

        esquerda.subheader("Candidaturas por estado e sexo")
        por_uf = cand.groupby(["uf", "sexo"]).size().reset_index(name="candidaturas")
        with esquerda:
            mostrar(barras(por_uf, "uf"))

        direita.subheader("% que mudou de cor, por estado")
        if trans.empty:
            direita.info("Sem candidatos nas duas eleições com esses filtros.")
        else:
            with direita:
                mostrar(barras_taxa(trans, "uf"))

        st.divider()
        st.subheader("Detalhar um estado")
        uf_sel = st.selectbox("Estado", sorted(cand["uf"].unique()))
        cand_uf = cand[cand["uf"] == uf_sel]
        trans_uf = trans[trans["uf"] == uf_sel]

        municipios = cand_uf.groupby("municipio").size().sort_values(ascending=False).index.tolist()
        top20 = municipios[:20]

        st.subheader(f"{uf_sel}: 20 municípios com mais candidaturas")
        por_mun = (cand_uf[cand_uf["municipio"].isin(top20)]
                   .groupby(["municipio", "sexo"]).size().reset_index(name="candidaturas"))
        mostrar(barras(por_mun, "municipio", top20))

        st.subheader(f"{uf_sel}: municípios com maior % de mudança de cor")
        ranking = (trans_uf.groupby("municipio")["mudou"]
                   .agg(candidatos="size", mudaram="sum", taxa="mean")
                   .reset_index())
        ranking = ranking[ranking["candidatos"] >= MIN_CANDIDATOS]
        ranking = ranking.sort_values("taxa", ascending=False).head(15)
        if ranking.empty:
            st.info(f"Nenhum município com pelo menos {MIN_CANDIDATOS} candidatos nas duas eleições.")
        else:
            ranking["taxa"] = ranking["taxa"].map(formatar_pct)
            ranking = ranking.rename(columns={
                "municipio": "Município",
                "candidatos": "Candidatos nas duas eleições",
                "mudaram": "Mudaram de cor",
                "taxa": "% que mudou",
            })
            st.dataframe(ranking, hide_index=True)
            st.caption(f"Municípios com pelo menos {MIN_CANDIDATOS} candidatos nas duas eleições. "
                       "O município é o da candidatura em 2024.")

        mun_sel = st.selectbox("Município", municipios)
        cand_mun = cand_uf[cand_uf["municipio"] == mun_sel]
        trans_mun = trans_uf[trans_uf["municipio"] == mun_sel]

        st.subheader(f"{mun_sel} ({uf_sel}): raça/cor e sexo")
        detalhe = cand_mun.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
        mostrar(barras(detalhe, "cor", ORDEM_COR))

        st.subheader(f"{mun_sel} ({uf_sel}): mudança de cor")
        if trans_mun.empty:
            st.info("Nenhum candidato deste município disputou as duas eleições com esses filtros.")
        else:
            m1, m2 = st.columns(2)
            m1.metric("Candidatos nas duas eleições", formatar_num(len(trans_mun)))
            m2.metric("% que mudou de cor", formatar_pct(trans_mun["mudou"].mean()))

            esquerda, direita = st.columns(2)

            esquerda.subheader("Cor em 2020 x cor em 2024")
            with esquerda:
                mostrar(mapa_calor(trans_mun))

            direita.subheader("Trocas mais frequentes")
            trocas_mun = tabela_trocas(trans_mun)
            if trocas_mun.empty:
                direita.info("Ninguém mudou de cor neste município.")
            else:
                direita.dataframe(trocas_mun, hide_index=True)

            st.subheader("% que mudou de cor, por sexo")
            mostrar(barras_taxa(trans_mun, "sexo"))
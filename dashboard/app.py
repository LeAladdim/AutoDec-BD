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
COR_SEXO_ESCURO = {"FEMININO": "#E07A6A", "MASCULINO": "#8FB3D9"}
COR_BARRA = "#2C3E50"
COR_BARRA_ESCURO = "#8FB3D9"
MIN_CANDIDATOS = 30

ESTILO = """
<style>
.cabecalho { border-bottom: 2px solid currentColor; padding-bottom: 0.7rem; margin-bottom: 1.2rem; }
.cabecalho .tipo { font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; opacity: 0.65; }
.cabecalho .titulo { font-family: Georgia, "Times New Roman", serif; font-weight: 700;
                     font-size: 2.1rem; line-height: 1.2; margin: 0.25rem 0 0.45rem 0; }
.cabecalho .fonte { font-size: 0.85rem; opacity: 0.7; }
.indicadores { display: flex; flex-wrap: wrap; border-bottom: 1px solid rgba(128,128,128,0.5);
               margin-bottom: 1rem; }
.indicador { flex: 1; min-width: 150px; padding: 0.4rem 1rem 0.8rem 1rem;
             border-left: 1px solid rgba(128,128,128,0.4); }
.indicador:first-child { border-left: none; padding-left: 0; }
.indicador .rotulo { font-size: 0.75rem; letter-spacing: 0.06em; text-transform: uppercase; opacity: 0.7; }
.indicador .valor { font-family: Georgia, "Times New Roman", serif; font-size: 1.9rem; font-weight: 700; }
</style>
"""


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


def indicador(rotulo, valor, dica=""):
    return (f'<div class="indicador" title="{dica}">'
            f'<div class="rotulo">{rotulo}</div><div class="valor">{valor}</div></div>')


def filtro(local, rotulo, coluna, ordem=None):
    opcoes = sorted(candidaturas[coluna].unique())
    if ordem:
        opcoes = [o for o in ordem if o in opcoes]
    return local.multiselect(rotulo, opcoes, default=opcoes, wrap=True)


def tema_escuro():
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False


def mostrar(fig):
    escuro = tema_escuro()
    texto = "#E6E6E6" if escuro else "#222222"
    grade = "#444444" if escuro else "#CCCCCC"
    fig.update_layout(
        template="simple_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=texto, size=13),
        margin=dict(l=10, r=10, t=10, b=10),
    )
    fig.update_xaxes(linecolor=texto)
    fig.update_yaxes(linecolor=texto, gridcolor=grade)
    st.plotly_chart(fig, theme=None)


def barras(dados, x, ordem_x=None):
    cores = COR_SEXO_ESCURO if tema_escuro() else COR_SEXO
    fig = px.bar(dados, x=x, y="candidaturas", color="sexo",
                 color_discrete_map=cores,
                 category_orders={x: ordem_x} if ordem_x else None)
    if modo == "Percentual":
        fig.update_layout(barnorm="percent")
        fig.update_yaxes(title="% das candidaturas", ticksuffix="%")
    return fig


def mapa_calor(dados):
    matriz = pd.crosstab(dados["cor_2020"], dados["cor_2024"])
    matriz = matriz.reindex(index=ORDEM_COR, columns=ORDEM_COR, fill_value=0)
    escala = "Greys_r" if tema_escuro() else "Greys"
    return px.imshow(matriz, text_auto=True, color_continuous_scale=escala,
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
    cor = COR_BARRA_ESCURO if tema_escuro() else COR_BARRA
    fig = px.bar(taxa, x=x, y="taxa", text_auto=".1%",
                 color_discrete_sequence=[cor], labels={"taxa": "% que mudou"})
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
    st.markdown(ESTILO, unsafe_allow_html=True)
    st.markdown(
        '<div class="cabecalho">'
        '<div class="tipo">TSE · Eleições municipais de 2020 e 2024</div>'
        '<div class="titulo">Mudança de autodeclaração racial</div>'
        '<div class="fonte">Fonte: microdados públicos do TSE (BA, GO, PA, PR e SP). '
        'O título de eleitor é armazenado apenas como hash anônimo.</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    if cand.empty:
        st.warning("Nenhum registro com esses filtros. Amplie a seleção nos filtros ao final da página.")
        st.stop()

    mudou = "-" if trans.empty else formatar_pct(trans["mudou"].mean())
    indicadores = [
        indicador("Candidaturas", formatar_num(len(cand))),
        indicador("% de mulheres", formatar_pct((cand["sexo"] == "FEMININO").mean())),
        indicador("% de pretas e pardas", formatar_pct(cand["cor"].isin(["Preta", "Parda"]).mean())),
        indicador("% que mudou de cor", mudou, "Considera só candidatos presentes nas duas eleições."),
    ]
    st.markdown('<div class="indicadores">' + "".join(indicadores) + "</div>", unsafe_allow_html=True)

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

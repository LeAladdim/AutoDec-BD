"""Dashboard: mudança de autodeclaração racial de candidatos (TSE 2020 e 2024).

Para rodar:  streamlit run dashboard/app.py
O app lê o banco PostgreSQL pela variável DATABASE_URL
(arquivo .env no seu computador ou Secrets no Streamlit Cloud).
"""
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine

# Lê o arquivo .env (se existir) para pegar a DATABASE_URL
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

st.set_page_config(page_title="Mudança de autodeclaração racial", page_icon="📊", layout="wide")

# Ordem em que as cores aparecem nos gráficos
ORDEM_COR = ["Branca", "Preta", "Parda", "Amarela", "Indígena"]


# ------------------------------------------------------------ dados
def pegar_url_banco():
    """Procura a DATABASE_URL no .env ou nos Secrets do Streamlit."""
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            url = st.secrets["DATABASE_URL"]
        except Exception:
            st.error("DATABASE_URL não configurada. Veja o README (Passo 3).")
            st.stop()
    # A Aiven entrega "postgres://", mas o SQLAlchemy quer outro prefixo
    return url.replace("postgres://", "postgresql+psycopg://", 1)


@st.cache_data(ttl=900, show_spinner="Carregando dados do banco...")
def carregar_dados():
    """Busca as duas tabelas no banco e devolve dois DataFrames."""
    engine = create_engine(pegar_url_banco())

    # Uma linha por candidatura (candidato x eleição)
    candidaturas = pd.read_sql(
        """SELECT f.ano, f.uf, u.regiao, f.municipio, f.sexo, c.cor
           FROM fato_candidatura f
           JOIN dim_uf u  ON u.uf = f.uf
           JOIN dim_cor c ON c.cor_cod = f.cor_cod""",
        engine,
    )
    candidaturas["municipio"] = candidaturas["municipio"].fillna("(não informado)")

    # Uma linha por candidato que disputou 2020 e 2024
    transicoes = pd.read_sql(
        """SELECT t.uf, u.regiao, t.sexo,
                  c20.cor AS cor_2020, c24.cor AS cor_2024, t.mudou
           FROM fato_transicao t
           JOIN dim_uf u    ON u.uf = t.uf
           JOIN dim_cor c20 ON c20.cor_cod = t.cor_2020
           JOIN dim_cor c24 ON c24.cor_cod = t.cor_2024""",
        engine,
    )
    transicoes["mudou"] = transicoes["mudou"].astype(bool)
    return candidaturas, transicoes


def formatar_pct(valor):
    """0.1234 vira '12,3%'."""
    return f"{valor:.1%}".replace(".", ",")


def formatar_num(valor):
    """12345 vira '12.345'."""
    return f"{valor:,}".replace(",", ".")


# ------------------------------------------------------------ filtros
candidaturas, transicoes = carregar_dados()

st.sidebar.header("Filtros")


def filtro(rotulo, coluna, ordem=None):
    """Cria um multiselect com todas as opções marcadas e devolve a seleção."""
    opcoes = sorted(candidaturas[coluna].unique())
    if ordem:  # coloca as opções na ordem desejada (usado nas cores)
        opcoes = [o for o in ordem if o in opcoes]
    return st.sidebar.multiselect(rotulo, opcoes, default=opcoes)


anos = filtro("Ano", "ano")
regioes = filtro("Região", "regiao")
sexos = filtro("Sexo", "sexo")
cores = filtro("Raça/Cor", "cor", ordem=ORDEM_COR)

# Alternador de métrica: vale para os gráficos de barras de candidaturas
st.sidebar.header("Exibição")
modo = st.sidebar.radio("Mostrar gráficos como", ["Quantidade", "Percentual"])

# Aplica os filtros. A tabela de transições não tem ano (cada linha já cobre 2020 e 2024)
# e, para ela, o filtro de Raça/Cor usa a cor declarada em 2024.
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


def barras(dados, x, ordem_x=None):
    """Barras de candidaturas por sexo, em Quantidade ou Percentual."""
    em_percentual = modo == "Percentual"
    fig = px.bar(dados, x=x, y="candidaturas", color="sexo",
                 barnorm="percent" if em_percentual else None,
                 category_orders={x: ordem_x} if ordem_x else None)
    if em_percentual:
        fig.update_yaxes(title="% das candidaturas", ticksuffix="%")
    return fig


# ------------------------------------------------------------ cabeçalho e KPIs
st.title("Mudança de autodeclaração racial (2020 e 2024)")
st.caption("Fonte: microdados públicos do TSE (BA, GO, PA, PR e SP). "
           "Nenhum dado pessoal é armazenado: o título de eleitor virou um hash anônimo.")

if cand.empty:
    st.warning("Nenhum registro com esses filtros. Amplie a seleção na barra lateral.")
    st.stop()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Candidaturas", formatar_num(len(cand)))
col2.metric("% de mulheres", formatar_pct((cand["sexo"] == "FEMININO").mean()))
col3.metric("% de pretas e pardas", formatar_pct(cand["cor"].isin(["Preta", "Parda"]).mean()))
if trans.empty:
    col4.metric("% que mudou de cor", "—")
else:
    col4.metric("% que mudou de cor", formatar_pct(trans["mudou"].mean()),
                help="Só candidatos presentes nas duas eleições. "
                     "Não depende do filtro de Ano, e o filtro de Raça/Cor usa a cor de 2024.")

if modo == "Percentual":
    st.caption("Modo Percentual: cada barra soma 100% e mostra a participação de cada sexo.")

aba_geral, aba_mudanca, aba_estado = st.tabs(["Visão geral", "Mudança de cor", "Por estado"])

# ------------------------------------------------------------ aba 1: visão geral
with aba_geral:
    esquerda, direita = st.columns(2)

    esquerda.subheader("Candidaturas por raça/cor e sexo")
    por_cor = cand.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
    esquerda.plotly_chart(barras(por_cor, "cor", ORDEM_COR))

    direita.subheader("Candidaturas por ano e sexo")
    por_ano = cand.groupby(["ano", "sexo"]).size().reset_index(name="candidaturas")
    por_ano["ano"] = por_ano["ano"].astype(str)  # evita eixo com 2021, 2022...
    direita.plotly_chart(barras(por_ano, "ano"))

# ------------------------------------------------------------ aba 2: mudança de cor
with aba_mudanca:
    if trans.empty:
        st.info("Nenhum candidato presente nas duas eleições com esses filtros.")
    else:
        st.subheader("Cor declarada em 2020 x cor declarada em 2024")
        # Tabela cruzada: linhas = cor em 2020, colunas = cor em 2024
        matriz = pd.crosstab(trans["cor_2020"], trans["cor_2024"])
        matriz = matriz.reindex(index=ORDEM_COR, columns=ORDEM_COR, fill_value=0)
        st.plotly_chart(
            px.imshow(matriz, text_auto=True, color_continuous_scale="Oranges",
                      labels={"x": "Cor em 2024", "y": "Cor em 2020", "color": "Candidatos"}))
        st.caption("A diagonal mostra quem manteve a cor declarada.")

        esquerda, direita = st.columns(2)

        esquerda.subheader("Trocas mais frequentes")
        trocas = (
            trans[trans["mudou"]]
            .groupby(["cor_2020", "cor_2024"]).size()
            .reset_index(name="candidatos")
            .sort_values("candidatos", ascending=False)
            .head(10)
            .rename(columns={"cor_2020": "De (2020)", "cor_2024": "Para (2024)"})
        )
        esquerda.dataframe(trocas, hide_index=True)

        direita.subheader("% que mudou de cor, por sexo")
        por_sexo = trans.groupby("sexo")["mudou"].mean().reset_index(name="taxa")
        direita.plotly_chart(
            px.bar(por_sexo, x="sexo", y="taxa", labels={"taxa": "% que mudou"})
            .update_yaxes(tickformat=".0%"))

# ------------------------------------------------------------ aba 3: por estado
with aba_estado:
    esquerda, direita = st.columns(2)

    esquerda.subheader("Candidaturas por estado e sexo")
    por_uf = cand.groupby(["uf", "sexo"]).size().reset_index(name="candidaturas")
    esquerda.plotly_chart(barras(por_uf, "uf"))

    direita.subheader("% que mudou de cor, por estado")
    if trans.empty:
        direita.info("Sem candidatos nas duas eleições com esses filtros.")
    else:
        mudanca_uf = trans.groupby("uf")["mudou"].mean().reset_index(name="taxa")
        direita.plotly_chart(
            px.bar(mudanca_uf, x="uf", y="taxa", labels={"taxa": "% que mudou"})
            .update_yaxes(tickformat=".0%"))

    # Drill-down: estado -> município
    st.divider()
    st.subheader("Detalhar um estado")
    uf_sel = st.selectbox("Escolha um estado", sorted(cand["uf"].unique()))
    cand_uf = cand[cand["uf"] == uf_sel]

    # Os 20 municípios com mais candidaturas, do maior para o menor
    top20 = cand_uf.groupby("municipio").size().nlargest(20).index.tolist()

    st.markdown(f"**{uf_sel}: 20 municípios com mais candidaturas**")
    por_mun = (cand_uf[cand_uf["municipio"].isin(top20)]
               .groupby(["municipio", "sexo"]).size().reset_index(name="candidaturas"))
    st.plotly_chart(barras(por_mun, "municipio", top20))

    mun_sel = st.selectbox("Escolha um município", top20)
    cand_mun = cand_uf[cand_uf["municipio"] == mun_sel]
    st.markdown(f"**{mun_sel} ({uf_sel}): raça/cor x sexo**")
    detalhe = cand_mun.groupby(["cor", "sexo"]).size().reset_index(name="candidaturas")
    st.plotly_chart(barras(detalhe, "cor", ORDEM_COR))

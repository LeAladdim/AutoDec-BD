# Gênero x Raça/Cor nas candidaturas eleitorais (TSE 2020 e 2024)

Projeto de Big Data / Engenharia de Dados: um pipeline completo (infraestrutura como código, ETL, banco relacional e dashboard interativo) que analisa o cruzamento **gênero x raça/cor** nas candidaturas de cinco estados (BA, GO, PA, PR e SP) e a **mudança na autodeclaração racial** de candidatos que disputaram as eleições de 2020 e 2024.

- **Grupo:** _preencher nomes dos integrantes_
- **Disciplina / Professor:** _preencher_
- **Dashboard publicado:** _colar aqui o link do Streamlit Cloud_

## 1. Problema, impacto e ODS

Pessoas negras (pretas e pardas) são maioria da população brasileira, e as mulheres são mais da metade do eleitorado, mas a presença delas nas candidaturas e nos cargos eleitos não acompanha esse peso. O cruzamento das duas dimensões (**interseccionalidade**) mostra desigualdades que cada dimensão sozinha esconde, como o caso das mulheres negras.

O projeto também mede um fenômeno que afeta a qualidade dessas estatísticas: candidatos que **mudam a raça/cor declarada** de uma eleição para outra, o que influencia o cumprimento de cotas e a leitura dos indicadores.

- **ODS 5** (Igualdade de gênero) e **ODS 18** (Igualdade étnico-racial, a ODS brasileira).
- **Valor gerado:** indicadores abertos para pesquisa, imprensa, partidos e órgãos de controle acompanharem a representação por gênero e raça/cor e a consistência da autodeclaração.

**Indicadores (KPIs) do dashboard:** total de candidaturas, % de mulheres, % de pessoas pretas e pardas, taxa de eleição e % de candidatos que mudaram de cor entre 2020 e 2024.

## 2. Arquitetura

```mermaid
flowchart LR
    A[CSVs do TSE<br/>2020 e 2024<br/>5 estados] --> B[ETL em Python<br/>etl/carga.py]
    B -->|limpeza, anonimização,<br/>cruzamento 2020 x 2024| C[(PostgreSQL<br/>Aiven Free Tier)]
    T[Terraform<br/>terraform/] -.provisiona.-> C
    C --> D[Dashboard Streamlit<br/>dashboard/app.py]
    D --> E[Streamlit Community Cloud]
```

```
.
├── terraform/    # Infraestrutura como código (banco PostgreSQL na Aiven)
├── etl/          # carga.py (pipeline) e schema.sql (modelo Estrela)
├── dashboard/    # app.py (Streamlit) e requirements.txt
├── dados/        # CSVs do TSE (não versionados)
├── .env.example  # modelo das variáveis secretas
└── README.md
```

## 3. Conformidade com a LGPD

Os microdados do TSE são públicos, mas contêm dados pessoais. O pipeline aplica minimização e anonimização:

| Dado do TSE | Tratamento |
|---|---|
| Nome, nome social, CPF, e-mail | **Nunca lidos** (o ETL usa só as colunas listadas em `COLUNAS`) |
| Data de nascimento | Lida só para **calcular a idade** na data da eleição e **descartada** em seguida. A data não é gravada |
| Título de eleitor | Usado só em memória para ligar 2020 a 2024 e convertido em **hash SHA-256 com sal secreto** (16 caracteres). O número original não é gravado |
| Sexo, raça/cor, idade, município, cargo, situação | Mantidos, por serem necessários à análise e não identificarem a pessoa isoladamente |

O sal (`SALT`) fica no `.env` e nunca é versionado. Sem ele, não é possível reconstruir os títulos a partir dos hashes (que são apenas IDs anônimos para cruzar as duas eleições).

## 4. Os 5 V's e tipos de dados

- **Volume:** cerca de 213 MB em 10 arquivos CSV (5 estados x 2 eleições), com aproximadamente 185 mil candidaturas só em 2024. Após selecionar 8 colunas (e descartar a data de nascimento depois de calcular a idade), o banco fica muito abaixo do limite de 1 GB do plano gratuito.
- **Variedade:** dados **estruturados** (tabelas CSV com colunas tipadas), com campo numérico (idade), categóricos (sexo, cor, cargo, situação) e geográficos (UF, município).
- **Velocidade:** carga em **lote**. Os dados são divulgados a cada eleição e não há fluxo contínuo; o pipeline é reexecutável do zero.
- **Veracidade:** os dados exigem tratamento: títulos de eleitor corrompidos por notação científica, duplicatas, códigos de raça/cor fora do padrão (não informado, não divulgável), valores especiais (`#NULO`, `-1`, `-3`) e sexo "NÃO DIVULGÁVEL". O ETL descarta ou normaliza esses casos e registra o que foi removido.
- **Valor:** transforma registros eleitorais em indicadores de representação interseccional e de consistência da autodeclaração, apoiando as ODS 5 e 18.

## 5. Modelo de dados (Estrela)

**Justificativa:** o dashboard faz consultas analíticas de agregação (contagens e taxas por gênero, raça/cor, ano, região e município). O modelo Estrela, com tabelas fato no centro e dimensões pequenas ao redor, deixa essas consultas simples (poucos *joins*), rápidas e fáceis de entender, e o volume de dados não justifica a normalização adicional do Snowflake.

### Dicionário de dados

**`fato_candidatura`** (uma linha por candidato x eleição)

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_anon` | VARCHAR(16) | Hash SHA-256 (com sal) do título de eleitor. Chave anônima do candidato |
| `ano` | SMALLINT | Ano da eleição (FK `dim_ano`) |
| `uf` | VARCHAR(2) | Estado (FK `dim_uf`) |
| `municipio` | VARCHAR(100) | Unidade eleitoral (município) |
| `cargo` | VARCHAR(60) | Cargo disputado |
| `sexo` | VARCHAR(30) | Gênero declarado (FK `dim_genero`) |
| `cor_cod` | SMALLINT | Código de raça/cor, de 1 a 5 (FK `dim_cor`) |
| `idade` | SMALLINT | Idade em anos na data da eleição (calculada no ETL; 16 a 110) |
| `situacao` | VARCHAR(60) | Situação no turno (eleito, suplente, não eleito...) |
| `eleito` | BOOLEAN | Verdadeiro se a situação começa com "ELEITO" |

**`fato_transicao`** (uma linha por candidato presente em 2020 e 2024)

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_anon` | VARCHAR(16) | Chave anônima do candidato |
| `uf`, `sexo` | | Estado e sexo em 2024 |
| `cor_2020`, `cor_2024` | SMALLINT | Código de raça/cor declarado em cada eleição (FK `dim_cor`) |
| `mudou` | BOOLEAN | `cor_2020 <> cor_2024` |

**Dimensões:** `dim_ano` (ano), `dim_uf` (uf, região), `dim_cor` (código 1 a 5 e nome: Branca, Preta, Parda, Amarela, Indígena) e `dim_genero` (valores de sexo presentes nos dados).

### Regras de negócio

1. **Anonimização:** o título de eleitor é convertido em hash com sal antes de qualquer gravação.
2. **Escopo de cor/raça:** só os códigos 1 a 5 entram na análise. Códigos de "não informado" ou "não divulgável" são excluídos para não contar como "mudança de cor" quem apenas passou a declarar.
3. **Deduplicação:** um registro por candidato e eleição (`id_anon`, `ano`).
4. **Candidato recorrente:** quem tem o mesmo `id_anon` em 2020 e 2024.
5. **Mudou de cor:** candidato recorrente cujo código de cor em 2024 é diferente do de 2020.
6. **Eleito:** situação no turno iniciada por "ELEITO" (inclui eleito por QP e por média).
7. **Taxa de eleição:** candidaturas com `eleito = verdadeiro` dividido pelo total de candidaturas do recorte.
8. **Interseccionalidade:** os indicadores são sempre cruzados por sexo x raça/cor.
9. **Limitação:** a transição de cor só existe para quem disputou as duas eleições, e o filtro de Ano não se aplica a ela.

## 6. Guia de reprodução (do zero)

### Pré-requisitos
- Conta gratuita na [Aiven](https://aiven.io) e um **token de API** (Console > User information > Tokens)
- [Terraform](https://developer.hashicorp.com/terraform/install) 1.3 ou superior
- Python 3.10 a 3.13
- Os 10 CSVs do TSE na pasta `dados/` (veja `dados/LEIA-ME.md`)

### Passo 1: clonar e preparar o ambiente
```bash
git clone <URL-DO-REPOSITORIO>
cd tse-candidaturas
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/Mac: source .venv/bin/activate
pip install -r etl/requirements.txt -r dashboard/requirements.txt
```

### Passo 2: provisionar o banco com Terraform
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # edite com seu token e o nome do projeto
terraform init
terraform plan
terraform apply
terraform output -raw postgresql_service_uri
cd ..
```
No plano gratuito, se o `plan` reclamar do nome do plano ou da nuvem, ajuste as variáveis `plan` e `cloud_name` em `terraform/variables.tf` conforme o console da Aiven.

### Passo 3: configurar os segredos
```bash
cp .env.example .env
```
Edite o `.env`: cole a URI do passo anterior em `DATABASE_URL` e invente uma frase longa para `SALT`. O `.env` não é versionado.

### Passo 4: rodar o ETL
```bash
python etl/carga.py --dry-run   # opcional: só valida os CSVs e mostra contagens
python etl/carga.py             # cria o esquema e carrega o banco
```

### Passo 5: rodar o dashboard localmente
```bash
streamlit run dashboard/app.py
```

### Passo 6: publicar no Streamlit Community Cloud
1. Suba o repositório no GitHub.
2. Em [share.streamlit.io](https://share.streamlit.io), crie um app apontando para `dashboard/app.py`.
3. Em **Advanced settings > Secrets**, cole: `DATABASE_URL = "postgres://..."` (a mesma URI).
4. Copie o link público gerado para o topo deste README.

## 7. Segurança

- Nenhuma senha, token ou chave no código. `.env`, `*.tfvars`, `*.tfstate` e `dados/` estão no `.gitignore`.
- O arquivo de estado do Terraform (`*.tfstate`) guarda a senha do banco e por isso nunca é versionado.
- Segredos de deploy ficam nos **Secrets** do Streamlit Cloud. Para automações no GitHub, use *Settings > Secrets and variables > Actions* (`AIVEN_API_TOKEN`, `DATABASE_URL`).
- Se algum segredo vazar, revogue o token na Aiven e troque a senha do banco.

## 8. Limitações

- Cobre cinco estados (BA, GO, PA, PR, SP) e duas eleições municipais.
- O cruzamento depende do título de eleitor ser idêntico nos dois anos.
- A autodeclaração é um dado declaratório, e a mudança de código não indica irregularidade por si só.
- O plano gratuito da Aiven pode desligar serviços sem uso. Se o dashboard falhar, religue o serviço no console.

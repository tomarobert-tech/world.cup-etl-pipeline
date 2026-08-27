"""
Teste pentru pipeline-ul ETL World Cup 2026.
Ruleaza cu: pytest test_pipeline.py -v

Aceste teste verifica STRUCTURA si CALITATEA datelor produse de transform.py,
nu conexiunea reala la baza de date (acelea ar fi teste de integrare,
diferite de testele unitare de mai jos).

Notă: coloanele testate mai jos sunt cele documentate în README si în schema
SQL (upgrade_baza_date.sql). Dacă vreo asertiune pică imediat cu o eroare de
tip "coloana nu există", verifică numele exact al coloanei din DataFrame-ul
returnat de transforma_date_world_cup() și ajustează - e un semn bun (arată
că testul chiar verifică ceva real), nu o eroare de test.
"""

import pandas as pd
import pytest

from transform import transforma_date_world_cup
from extract import extrage_meciuri_world_cup


# ---------------------------------------------------------------------------
# Fixture: ruleaza transformarea o singura data, refolosita de toate testele
# de mai jos - evita sa citim fisierul JSON de N ori, o data per test.
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def df_meciuri():
    df = transforma_date_world_cup()
    if df is None:
        pytest.fail(
            "transforma_date_world_cup() a returnat None - "
            "verifica daca exista date valide in data_raw/."
        )
    return df


# ---------------------------------------------------------------------------
# Teste de baza: datele exista si au forma asteptata
# ---------------------------------------------------------------------------

def test_transform_returns_dataframe(df_meciuri):
    """Rezultatul trebuie sa fie un DataFrame Pandas, nu None sau alt tip."""
    assert isinstance(df_meciuri, pd.DataFrame)


def test_transform_has_rows(df_meciuri):
    """Trebuie sa existe cel putin un meci procesat - un DataFrame gol e un
    semn ca ceva s-a stricat in extract sau transform, chiar daca nu a
    aparut nicio eroare vizibila in terminal."""
    assert len(df_meciuri) > 0


def test_expected_columns_exist(df_meciuri):
    """Coloanele esentiale pentru schema din PostgreSQL trebuie sa existe,
    altfel load.py va esua la insert cu o eroare greu de interpretat."""
    coloane_asteptate = {
        "id_meci",
        "faza_competitie",
        "goluri_gazda",
        "goluri_oaspete",
        "eficienta_atac",
        "meci_cu_prelungiri",
    }
    coloane_lipsa = coloane_asteptate - set(df_meciuri.columns)
    assert not coloane_lipsa, f"Lipsesc coloanele: {coloane_lipsa}"


# ---------------------------------------------------------------------------
# Teste de calitate a datelor: exact genul de garantie pe care README-ul
# spune ca .dropna() si defensive loading o ofera - le verificam explicit,
# ca sa fim siguri ca chiar functioneaza, nu doar ca asa spune codul.
# ---------------------------------------------------------------------------

def test_no_nulls_in_critical_columns(df_meciuri):
    """id_meci si scorurile nu ar trebui sa fie niciodata NULL - daca sunt,
    inseamna ca .dropna() din transform.py nu a prins tot."""
    coloane_critice = ["id_meci", "goluri_gazda", "goluri_oaspete"]
    for coloana in coloane_critice:
        assert df_meciuri[coloana].isnull().sum() == 0, (
            f"Coloana '{coloana}' contine valori NULL"
        )


def test_scores_are_numeric_and_non_negative(df_meciuri):
    """Golurile trebuie sa fie numere intregi >= 0 - un gol negativ sau un
    string in loc de numar ar strica orice agregare SQL facuta ulterior
    (ex. SUM, AVG din query-urile din README)."""
    for coloana in ["goluri_gazda", "goluri_oaspete"]:
        assert pd.api.types.is_numeric_dtype(df_meciuri[coloana]), (
            f"Coloana '{coloana}' nu e numerica"
        )
        assert (df_meciuri[coloana] >= 0).all(), (
            f"Coloana '{coloana}' contine valori negative"
        )


def test_meci_cu_prelungiri_is_boolean(df_meciuri):
    """Coloana calculata ar trebui sa fie strict True/False - altfel
    PostgreSQL poate refuza insertul in coloana BOOLEAN din schema."""
    valori_unice = set(df_meciuri["meci_cu_prelungiri"].unique())
    assert valori_unice <= {True, False}, (
        f"Valori neasteptate in meci_cu_prelungiri: {valori_unice}"
    )


def test_no_duplicate_matches(df_meciuri):
    """Fiecare id_meci trebuie sa apara o singura data - un duplicat ar
    strica agregarile (ex. SUM(goluri_gazda) ar numara acelasi meci de doua
    ori) si ar cauza o eroare de PRIMARY KEY la incarcarea in PostgreSQL."""
    assert df_meciuri["id_meci"].is_unique, (
        "Exista id_meci duplicate in datele transformate"
    )


# ---------------------------------------------------------------------------
# Test pentru rezilienta extract-ului (fallback-ul descris in README)
# ---------------------------------------------------------------------------

def test_extract_fails_gracefully_not_with_exception():
    """extrage_meciuri_world_cup() trebuie sa returneze None la eroare API
    (403/timeout), NU sa arunce o exceptie care ar opri tot pipeline-ul -
    exact comportamentul de rezilienta descris in README. Acest test face
    un apel real catre API (poate dura cateva secunde)."""
    rezultat = extrage_meciuri_world_cup()
    assert rezultat is None or isinstance(rezultat, (dict, list))
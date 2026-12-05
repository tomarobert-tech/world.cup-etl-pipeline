select
    id_meci,
    data_meci,
    faza_competitie,
    status,
    id_echipa_gazda,
    id_echipa_oaspete,
    goluri_gazda,
    goluri_oaspete,
    goluri_gazda + goluri_oaspete as goluri_total,
    meci_cu_prelungiri
from {{ source('worldcup', 'meciuri_world_cup') }}
with meciuri as (
    select * from {{ ref('stg_meciuri') }}
),

echipe as (
    select * from {{ ref('stg_echipe') }}
),

-- fiecare meci apare de două ori: o dată din perspectiva gazdei, o dată a oaspetelui
perspectiva_echipa as (
    select id_echipa_gazda as id_echipa,
           goluri_gazda    as goluri_marcate,
           goluri_oaspete  as goluri_primite
    from meciuri
    union all
    select id_echipa_oaspete,
           goluri_oaspete,
           goluri_gazda
    from meciuri
),

agregat as (
    select
        id_echipa,
        count(*)                                               as meciuri_jucate,
        sum(case when goluri_marcate > goluri_primite then 1 else 0 end) as victorii,
        sum(case when goluri_marcate = goluri_primite then 1 else 0 end) as egaluri,
        sum(case when goluri_marcate < goluri_primite then 1 else 0 end) as infrangeri,
        sum(goluri_marcate)                                    as goluri_marcate,
        sum(goluri_primite)                                    as goluri_primite
    from perspectiva_echipa
    group by id_echipa
)

select
    e.nume_echipa,
    a.meciuri_jucate,
    a.victorii,
    a.egaluri,
    a.infrangeri,
    a.goluri_marcate,
    a.goluri_primite,
    a.goluri_marcate - a.goluri_primite         as golaveraj,
    a.victorii * 3 + a.egaluri                  as puncte,
    dense_rank() over (order by a.goluri_marcate desc) as loc_goluri_marcate
from agregat a
join echipe e on e.id_echipa = a.id_echipa
order by puncte desc, golaveraj desc, goluri_marcate desc
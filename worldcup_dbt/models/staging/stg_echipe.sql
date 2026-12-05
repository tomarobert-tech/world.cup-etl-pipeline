select
    id_echipa,
    trim(nume_echipa) as nume_echipa
from {{ source('worldcup', 'echipe') }}
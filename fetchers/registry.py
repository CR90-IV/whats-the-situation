"""All adapters, in one list. The pipeline calls them by cadence."""

from fetchers.boe.adapter import BoeAdapter
from fetchers.carbon_intensity.adapter import CarbonIntensityAdapter
from fetchers.desnz_fuel.adapter import DesnzFuelAdapter
from fetchers.ea_flood.adapter import EaFloodAdapter
from fetchers.elexon.adapter import ElexonAdapter
from fetchers.met_office_warnings.adapter import MetOfficeWarningsAdapter
from fetchers.national_gas.adapter import NationalGasAdapter
from fetchers.neso_cmn.adapter import NesoCmnAdapter
from fetchers.ons_rti.adapter import OnsRtiAdapter
from fetchers.tfl_rail.adapter import TflRailAdapter
from fetchers.ukhsa_weather_health.adapter import UkhsaWeatherHealthAdapter

ADAPTERS = [
    ElexonAdapter(),
    NesoCmnAdapter(),
    CarbonIntensityAdapter(),
    NationalGasAdapter(),
    EaFloodAdapter(),
    MetOfficeWarningsAdapter(),
    UkhsaWeatherHealthAdapter(),
    TflRailAdapter(),
    DesnzFuelAdapter(),
    BoeAdapter(),
    OnsRtiAdapter(),
]
BY_ID = {a.id: a for a in ADAPTERS}

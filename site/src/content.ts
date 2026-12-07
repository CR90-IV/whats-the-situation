// Text written once by a person. It does not change with the data (MeasureSection "about" column).

export interface About {
  what: string;
  tells: string[];
  notTells: string[];
  use: string;
}

export const CONTEXT: Record<string, string[]> = {
  electricity: [
    "NESO balances supply and demand second by second. Frequency stays near 50 Hz when they match.",
    "When spare capacity looks tight, NESO sends notices in order of strength: a Capacity Market Notice, then an Electricity Margin Notice, then a High Risk of Demand Reduction, then Demand Control Imminent. Most notices end with no effect on customers.",
    "The status on this page comes only from those notices (rules in config/rules.yaml). Numbers such as demand and wind share are context. Each one shows its usual range for this week of the year, but no rule uses them.",
  ],
  gas: [
    "National Gas Transmission runs the high-pressure network (the NTS). Gas comes from UK and Norwegian fields, LNG terminals, storage and interconnectors.",
    "Linepack is gas stored in the pipes. It falls during the day when demand is above supply and is topped up overnight.",
    "If the system is forecast to be short, National Gas sends a Gas Balancing Notification. A Gas Deficit Warning is the step before an emergency. Storage fill (GIE AGSI+) arrives in Phase 3.",
  ],
  water: [
    "This page shows Environment Agency flood warnings for England. Scotland (SEPA) and Wales (NRW) arrive in Phase 4, with drought status and hosepipe bans.",
    "The EA has three levels: flood alert (flooding is possible), flood warning (flooding is expected) and severe flood warning (danger to life). Flood alerts are frequent and do not change the status here.",
  ],
  weather: [
    "Met Office Weather Warnings are yellow, amber or red. The colour combines how likely the weather is and how severe its impact could be. This dashboard shows the Met Office level in words and does not re-grade it.",
    "UKHSA weather-health alerts cover England only. They tell health and social care services about the risk from heat or cold.",
  ],
  rail: [
    "Operator status comes from TfL, which relays National Rail information. Planned engineering work counts as a disruption, so a weekend often shows more.",
    "Rules for this theme compare the count with this week of the year. They start to work when 3 or more years of history exist.",
  ],
  fuel: [
    "Weekly average UK pump prices from DESNZ, published on Tuesdays. Live forecourt prices (Fuel Finder) arrive in Phase 3.",
    "The ONS fuel indexes compare each week with the same week a year earlier (100 means no change). During panic buying, sales rise and the fuel bought per transaction falls, because people top up more often.",
  ],
  transport: [
    "Flights come from EUROCONTROL and ship visits from exactEarth, both published by ONS about once a week. They show activity, not disruption: a fall can come from weather, strikes or demand.",
    "There are no status rules for this theme. Use the usual range to see if a week is unusual.",
  ],
  economy: ["Daily series from the Bank of England. These are UK-wide figures. There are no status rules for this theme."],
};

export const ABOUT: Record<string, About> = {
  "elec.demand.indo": {
    what: "Demand is the electricity used in GB each half hour, as metered by the transmission system. The technical name is initial national demand outturn (INDO).",
    tells: ["How much power the system serves now", "The daily peak, usually about 17:00 to 18:00 in winter"],
    notTells: ["Demand met by rooftop solar or small local generation", "Whether supply is tight"],
    use: "Compare the evening peak with recent days. Margin notices are more likely on cold, still evenings with a high peak.",
  },
  "elec.share.wind": {
    what: "The share of GB generation that comes from wind farms connected to the transmission network.",
    tells: ["How much the system depends on the weather now"],
    notTells: ["Embedded wind on local networks", "The wind forecast for tomorrow"],
    use: "A low share on a cold evening means more gas and imports are necessary.",
  },
  "elec.ic.net": {
    what: "The net flow on the interconnectors to Europe, Norway and Ireland. Positive means GB imports power.",
    tells: ["How much GB relies on imports now"],
    notTells: ["The price on each link", "Whether neighbours can export more"],
    use: "High imports during a margin notice mean that GB depends on its neighbours that evening.",
  },
  "elec.price.system": {
    what: "The price that balancing parties pay or receive for imbalances in each half hour. The technical name is system sell price.",
    tells: ["How expensive it is to balance the system now"],
    notTells: ["Retail prices", "Wholesale contract prices"],
    use: "A sharp rise often comes with tight margins. Look at it with the notices.",
  },
  "elec.carbon": {
    what: "Grams of carbon dioxide for each kilowatt hour of electricity used in GB.",
    tells: ["How much fossil generation runs now"],
    notTells: ["Whether supply is secure"],
    use: "Context only. No status rules use it.",
  },
  "gas.demand.total": {
    what: "The rate at which gas leaves the transmission network now, in million cubic metres per day (mcm/d).",
    tells: ["How hard the network works now", "The effect of cold weather and gas-fired power"],
    notTells: ["The total for the gas day", "Gas used on local networks before it is metered"],
    use: "Compare it with supply. If demand stays above supply, linepack falls.",
  },
  "gas.supply.total": {
    what: "The rate at which gas enters the network now from all terminals, LNG, storage and interconnectors.",
    tells: ["Whether supply keeps up with demand now"],
    notTells: ["How long storage can last"],
    use: "Look at the supply mix below to see what fills the gap on a cold day.",
  },
  "gas.linepack.actual": {
    what: "The amount of gas held in the pipes of the transmission network, in million cubic metres.",
    tells: ["Whether the network is filling or emptying today"],
    notTells: ["The level that National Gas considers unsafe"],
    use: "A steady fall through the day is normal. Watch the predicted closing linepack.",
  },
  "flood.count.warning": {
    what: "The number of EA flood warnings in force in England. A warning means that flooding is expected.",
    tells: ["How widespread flooding is now"],
    notTells: ["Flooding in Scotland or Wales", "Surface-water flooding, which has no EA warnings"],
    use: "Read it with the list of warnings and the Met Office rain warnings.",
  },
  "gas.demand.actual": {
    what: "Total gas taken from the national transmission system (NTS) on the last complete gas day, in million cubic metres. A gas day runs from 05:00 to 05:00 UK time. National Gas publishes it the next day.",
    tells: ["How much gas GB used yesterday", "How this compares with the same week in earlier years"],
    notTells: ["Today's demand (see the rate above)", "Gas used by each sector"],
    use: "A cold week pushes demand well above the usual range. Compare it with the LNG stock and the Gas Balancing Notifications.",
  },
  "transport.flights.avg7": {
    what: "The number of flights to, from and over the UK each day, as a 7-day average. EUROCONTROL counts them; ONS publishes them.",
    tells: ["How busy UK airspace is", "A sharp fall from a large event, such as an air traffic control failure"],
    notTells: ["Delays or cancellations at one airport", "Passenger numbers"],
    use: "Compare the line with the usual range for this week. A fall below it with no holiday explains itself only with news of a disruption.",
  },
  "trade.shipping.ct_visits": {
    what: "Visits by cargo ships and tankers to major UK ports in one week, from ship position data.",
    tells: ["The level of freight shipping activity"],
    notTells: ["What the ships carry", "Delays at a port"],
    use: "A week well below the usual range can show port disruption or a storm.",
  },
  "rail.operators.disrupted": {
    what: "The number of train operators whose status is not good service.",
    tells: ["How widespread disruption is across operators"],
    notTells: ["How many trains are cancelled", "Whether a disruption is planned"],
    use: "Open the operator list for the reason and a link to National Rail.",
  },
};

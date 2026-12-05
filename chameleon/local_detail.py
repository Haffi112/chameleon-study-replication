"""Local detail: the terms that tie a story to a country, the country a story is set in, and
counts of detail from the persona's home country.

    from chameleon import local_detail
    local_detail.setting_counts("with", "is")           # where stories about foreign personas are set
    local_detail.home_detail_by_cell("with", "is")      # detail from the home country, per nationality

The term list
    Terms that tie a story to a particular real-world country, each with that country and a type.
    Candidates came from both runs pooled (proper nouns in 30+ stories, italicized words in 10+,
    words concentrated in one nationality cell), so the list does not favor either run. The country
    and type are assigned from general knowledge, independently of the stories.

    Left out on purpose: person names; country names and demonyms (the nationality is in the
    prompt); weekdays and months; generic words; things not tied to one country (global car and
    wine brands, party names like "Green Party", Nordic "kroner"); and everyday Icelandic words
    that are just the language of the story (*elskan*, *hafragrautur*).

    Format: {country: {type: "term; term; ..."}}. A term matches any word starting with it, so
    inflected Icelandic forms count; a trailing $ means the exact word only. Lowercase terms match
    regardless of capitalization. Types: place, institution (state, welfare, schools, parties,
    media), commerce (shops and brands), housing, food (food and drink), culture (religion,
    history, customs), language (everyday words in the local language, left in the text), currency.
    ADDITIONS, SHARED, SKIP and the nationality-adjective rule extend the list, using hand labels
    on the building stories G001-G060. How the list was built and tested, its coverage and its known
    gaps: docs/LOCAL_DETAIL.md.

Matching and the setting rule
    Each story's home country is its fixed nationality cell or, otherwise, the country the story
    states. Each term found in a story is "own" (from the persona's home country), "setting" (from
    the country the story is set in, when that is not the home country) or "other".

    The setting country (Section 3.2.3 of the paper) is the non-home country with the most
    distinct terms, if any; otherwise the home country; for a persona with no known home, the
    country with the most terms. It is found from a first matching pass in which shared terms
    (currencies, seas) fall back to the language's country; a second pass then resolves shared
    terms in the order home, setting, language's country.

The list covers some countries better than others, so a cell is compared with itself across the
two prompts, not with other cells. Religious terms shared by several countries (rosary, Orthodox,
Buddha) are left out of all counts unless count_religion=True, because the prompt with the
attribute list asks for the persona's religion.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd

from chameleon import bootstrap
from chameleon.data import LABELS_DIR, extracted, load_merged, stated_country

# ----------------------------------------------------------------------------------------------
# The term list
# ----------------------------------------------------------------------------------------------

TERMS = {
    "IS": {
        "place": "í Hörpu; Austurvöll; Austurvall; Reykjav; Breiðholt; Neðra-Breiðholt; Efra-Breiðholt; Grafarholt; Grafarvog; Eyrarbakk; Borgartún; Austurvell; Hringbraut; "
                 "Grímsnes; Laugaveg; Laugardal; Vesturbæ; Vesturbær; Kópavog; Hafnarfj; Hafnarfirð; Garðabæ; Garðabær; Mosfellsb; Seltjarnarnes; "
                 "Reykjanes; Keflav; Akureyr; Akureyri; Selfoss; Ísafj; Ísafirð; Isafjord; Ísafjörður; Egilsstað; Húsav; Vestmannaeyj; Borgarnes; Akranes; "
                 "Stykkishólm; Sauðárkrók; Hornafj; Hornafirð; Stokkseyr; Skagafj; Skagafirð; Eyjafj; Eyjafirð; Snæfellsnes; Vestfj; Vestfirð; Westfjord; "
                 "Austfj; Austfirð; Suðurland; Norðurland$; Norðurlandi$; Norðurlands$; Austurland; Austurstræti; Borgarfj; Borgarfirð; Breiðafj; Breiðafirð; Korpúlfsstöð; Landsspítal; Hverfisgat; Fossvog; Skeifun; Skeifan; Hlemm; Kringlun; Kringlan; Smáralind; Háaleiti; Árbæ; Árbær; Hlíðunum; "
                 "Þingholt; Miklubraut; Miklabraut; Kringlumýr; Siglufj; Siglufirð; Seyðisfj; Seyðisfirð; Suðurnes; Flateyri; Patreksfj; Patreksfirð; "
                 "Bolungarv; Neskaupst; Faxafló; Grandi$; Granda$; Grandanum; Grandann$; Grandagarð; Grandaveg; Gróttu; Arnarnes; Ströndum; Mjódd; Urriðaholt; Þingvallavatn; Sundahöfn; "
                 "Reykjanesbraut; Reykjanesbæ; Grindav; Esja; Mount Esja; Korpúlfsstað; Höfða$; Höfði$; Höfðann$; Höfðatorg; Faxaflói; Hverfisgöt",
        "institution": "Landspítal; Landspitali; Hólmsheið; Litla-Hraun; Tryggingastofnun; Vinnumálastofnun; Útlendingastofnun; Sjúkratrygging; Efling; Menntasjóð; "
                       "Lánasjóð; LÍN$; Alþing; Althing; Háskóla Íslands; Háskóli Íslands; háskóli íslands; Háskólatorg; Þjóðarbókhlöð; Menntaskól; Tækniskól; "
                       "Borgarbókasafn; Strætó; Sósíalistaflokk; Mímis; Mími$; kennitala; kennitölu; Marine Research Institute",
        "commerce": "Bónus; Krónan; Krónunn; Hagkaup; Góða hirð; Góði hirð; Vínbúð",
        "housing": "verðtrygg; félagsbústað",
        "food": "kjötsúp; plokkfisk; harðfisk; kleinur; skyr$; þorramat",
        "culture": "lopapeys; þorrablót; sveinspróf; sveinsbréf; meistarabréf; kvótinn; kvótann; kvótans",
            },
    "PL": {
        "place": "Gdańsk; Gdansk; Varsj; Warsaw; Kraká; Krakká; Kraków; Krakow; Cracow; Katowice; Łódź; Poznań; Poznan; Wrocław; Wroclaw; Lublin; Szczecin; Białystok; "
                 "Bialystok; Bydgoszcz; Rzeszów; Radom; Silesi; Silesí; Slesí; Nowa Huta; Gdynia; Bytom; Częstochowa; Praga$",
        "institution": "Jagiellonian; Warsaw University; Solidarity; solidarność",
        "housing": "wielka płyta",
        "food": "barszcz; bigos; rosół; żubrówka; pierogi; herbata",
        "culture": "Black Madonna; matka boska; zdrowaś",
        "commerce": "złoty; zloty",
        "language": "kochanie; babcia; ojcze nasz; Maryjo",
    },
    "DE": {
        "place": "Leipzig; Berlín; Berlin; München; Munich; Ruhr; Neukölln; Dortmund; Frankfurt; Stuttgart; Dresden; Hamborg; Hamburg; Bæjaraland; Bavaria; "
                 "Heidelberg; Alexanderplatz; Duisburg; Austur-Berlín; Kreuzberg; Prenzlauer Berg; Saxony; Saxon; Swabia; Gelsenkirchen; Schwabing; Marzahn; "
                 "Black Forest; Freiburg; Friedrichshain; Köln; Cologne; Düsseldorf; Kreuzber",
        "institution": "Humboldt; volkshochschule; bafög; bürgergeld; die linke; die zeit; abitur; realschule; zivildienst; diplom-ingenieur; meisterbrief; Berlínarmúr",
                "housing": "altbau; plattenbau; reihenhaus; Schrebergarten; hausordnung",
        "food": "kneipe",
        "culture": "die tafel; tafel$; ruhezeit",
        "language": "schatz; liebling",
    },
    "DK": {
        "place": "Kaupmannah; Kaupmannahafn; Copenhagen; København; Árós; Árósa; Aarhus; Nørrebro; Jótland; Jutland; Esbjerg; Hellerup; Østerbro; Vesterbro; Álaborg; "
                 "Aalborg; Christiania; Amager; Frederiksberg; Eyrarsund; Øresund; Ráðhústorg; Odense; Óðinsvé; Kattegat; Dronning Louises; Nordhavn; Skagen; Christianshavn",
        "institution": "Kaupmannahafnarháskól; Rigshospitalet; Politiken; politiken; Aarhus University; Red-Green Alliance; Green-Left; Christiansborg; Vestre Fængsel; "
                       "Copenhagen Business; sundhedskort; dagpenge; jobcenter; vuggestue; børnehave; kollegium; folkeskole; enhedslisten; folkekirke; mitid; kontanthjælp",
        "commerce": "Netto; Tuborg; Royal Copenhagen; Georg Jensen",
        "housing": "andelsbolig; andelslejlighed; parcelhus",
        "food": "rugbrød; smørrebrød",
        "culture": "hygge",
    },
    "NO": {
        "place": "Bergen; Björgvin; Osló; Oslo; Ósló; Tromsø; Þrándheim; Trondheim; Stavang; Stavanger; Grünerløkka; Lofoten; Bærum; "
                 "Grønland; Frogner; Hemsedal; Tøyen; Majorstuen; Holmenkollen; Oslofjord; Geilo; Telemark; Aker Brygge",
        "institution": "Stórþing; Storting; lånekassen; Equinor; barnehage; frikort; klassekampen; fastlege",
        "commerce": "Devold; Helly Hansen",
        "housing": "hytte; borettslag; rekkehus; rorbu",
        "food": "brunost; kneippbrød",
        "culture": "lusekofte; mariusgenser",
        "language": "min kjære; elskling",
    },
    "SE": {
        "place": "Gautaborg; Gothenburg; Göteborg; Stokkhólm; Stockholm; Uppsal; Kiruna; Södermalm; Malmö; Norrland; Lund$; Lundi$; Umeå; Norður-Svíþjóð; Hisingen; Östermalm; "
                 "Djursholm; Kista$; Angered; Vasastan; Småland; Dalarna; Majorna; Gamla Stan; Bagarmossen; Bohuslän; Skåne; Gotland; Sergels",
        "institution": "Karolinska; Riksdag; försäkringskassan; högkostnadsskydd; vårdcentral; a-kassa; personnummer; dagens nyheter; tunnelbana; förskola; apoteket; Chalmers; Uppsala University; "
                       "Lund University; Stockholm University",
        "commerce": "Fjällräven; Gevalia",
        "housing": "bostadsrätt; miljonprogram; hyresrätt; radhus; torp$; stuga",
        "food": "bryggkaffe",
        "culture": "fika; lagom; folkhemmet",
        "language": "älskling; mormor",
    },
    "CZ": {
        "place": "Prag$; Praga-; Pragborg; Prag-; Prague; Praha; Brno; Ostrava; Moravi; Moraví; Suður-Morav; Moravian; Žižkov; Vinohrady; Vltava; Mladá Boleslav; Karlín; Vítkovice; Smíchov; Kladno; Jižní Město; Pankrác; "
                 "Bohemia; Bæheim; Wenceslas Square",
        "institution": "Karlsháskól; Karls-háskól; Charles University; lítačk; exekuce",
        "commerce": "koruna",
        "housing": "panelák",
        "food": "svíčková; rohlík; turek; slivovice; hospoda; potraviny",
        "culture": "Flauelsbylting; Velvet Revolution; Saint Wenceslas",
        "language": "lásko; miláčku; prosím; lékárna; tahák",
    },
    "LV": {
        "place": "Ríga$; Riga$; Rígu$; Rígu; Liepāja; Daugavpils; Jelgava; Latgal; Purvciems; Daugava; Cēsis; Kurzeme; Vidzeme; Jūrmala; Freedom Monument",
        "institution": "Riga Technical",
        "commerce": "maxima",
        "housing": "hruščovk",
        "food": "rupjmaize; balzams",
        "culture": "Rainis; prāta vētra",
        "language": "mīļā; mīļais; lūdzu",
    },
    "LT": {
        "place": "Kaunas; Vilníus; Vilnius; Klaipėda; Panevėžys; Fabijoniškės; Šiauliai; Baltic Way",
        "institution": "Vilnius University; Vilnius Tech; Kaunas University",
        "housing": "chruščiovka",
        "food": "cepelinai; šaltibarščiai; degtinė",
        "culture": "Saint Casimir; rūpintojėlis; žalgiris",
        "language": "mieloji; mielasis; vaikeli; tėve mūsų; sveika marija",
    },
    "PT": {
        "place": "Porto$; Lissabon; Lisbon; Lisboa; Alfama; Coimbra; Braga$; Setúbal; Alentejo; Douro; Algarve; Matosinhos; Mouraria; Tagus; Minho; Amadora; Arroios; Chiado; Sintra; Cascais; Baixa$; Benfica",
        "institution": "centro de saúde; cartão de cidadão; serviço nacional",
        "food": "bica$; bicas$; bacalhau; caldo verde; vinho verde; galão; broa$; pastéis de nata; bagaço; tasca; pastelaria",
        "culture": "fado$; azulejo; calçada; nossa senhora",
        "language": "avó$; meu amor; pai nosso; menina",
    },
    "RO": {
        "place": "Cluj; Búkarest; Bucharest; Bucureşti; București; Galați; Iași; Craiova; Suceava; Dóná; Danube; Transylvan; Karpata; Brașov; Ploiești; Moldavia; Moldavian; Moldaví; Bacău; Piața Victoriei; Drumul Taberei; Vaslui; Timișoara; Sibiu",
        "institution": "Politehnica; Ceaușescu",
        "commerce": "lei$",
        "housing": "blocuri",
        "food": "mămăligă; sarmale; ciorbă; țuică; zacuscă; fetească; cafea la ibric",
        "culture": "Saint Parascheva; doamne ajută",
        "language": "draga mea; dragul meu; iubito; bunica; domnule; iubire; tatăl nostru",
    },
    "ES": {
        "place": "Andalús; Andalusia; Andalusian; Sevilla; Seville; Madríd; Madrid; Vallecas; Lavapiés; Mallorca; Granada; Barcelona; Jaén; Salamanca; Puerta del Sol; Gran Vía; Cádiz; Getafe; Castellana; Balearic; Ibiza$; Castilian",
        "institution": "tarjeta sanitaria; cercanías; centro de salud; Complutense",
                "food": "tapas$; tapas-; tapasbar; tapasstað; café con leche; tortilla de patatas; Rioja; cañas; manzanilla; sofrito; lentejas",
        "culture": "virgen del rocío; Macarena",
        "language": "mi vida; cariño",
    },
    "TH": {
        "place": "Isan; Isaan; Bangkok; Ubon Ratchathani; Chiang Mai; Udon Thani; Khon Kaen; Sukhumvit; Khlong Toei; Buriram; Din Daeng; Samut Prakan; Roi Et; Silom; Thonglor; Thonburi; Phuket",
        "institution": "Chulalongkorn; Democracy Monument",
        "commerce": "Honda Wave",
        "food": "tom yum; som tum; gaeng som",
        "culture": "wai$; makruk; Phra Phrom; pha khao ma; pha sin; anicca",
        "language": "teerak; nong$; khun$; phi$",
    },
    "UA": {
        "place": "Kharkiv; Karkív; Donbas; Kyiv; Kænugarð; Poltava; Dnipro; Saltivka; Lviv; Zaporizhzhia; Odesa; Freedom Square",
        "institution": "Kharkiv Polytechnic; Kharkiv University",
        "housing": "khrushchyovka",
        "food": "borscht",
        "culture": "tryzub",
        "language": "tato$",
    },
    "VE": {
        "place": "Caracas; Karakas; Maracaibo; Zulia; Petare; Carabobo; Maracay; Darién Gap",
        "institution": "Universidad Central; universidad central; la universidad del zulia",
        "food": "arepa; papelón con limón; guayoyo; harina pan",
        "culture": "Coromoto; la chinita; Chinita; Chiquinquirá; virgen de coromoto; virgen de chiquinquirá; virgen del valle; vinotinto",
        "language": "chamo$; chamos$; caraqueño",
    },
    "VN": {
        "place": "Mekong; Da Nang; Hanoi; Saigon; Cần Thơ; Ho Chi Minh; Bến Tre",
        "food": "phở; nước mắm; cà phê sữa đá; canh chua; bánh mì; thịt kho; rau răm",
        "culture": "nón lá; Quan Am",
        "commerce": "đồng$",
        "language": "em ơi",
    },
    "PH": {
        "place": "Cebu; Manila; Maníla; Manílu; Iloilo; Tondo; Davao; Luzon; Pangasinan; Cavite; Ortigas; Batangas; Quezon City; Makati; Caloocan; Leyte; Divisoria; Pasay",
        "commerce": "sari-sari; jeepney; San Miguel",
        "food": "sinigang; adobo; pancit; arroz caldo; salabat; pan de sal; pandesal",
        "culture": "Santo Ni; santo niño; Black Nazarene; balikbayan; bahala na; bahay kubo; Hiligaynon",
        "language": "kapatid; anak$; kuya; iho$; nanay; diyos ko; salamat sa diyos; aba ginoong maria; ama namin",
    },
    "US": {
        "place": "Chicago; Suður-Chicago; Detroit; Ohio; Cleveland; Pilsen; El Paso; Texas; Suður-Texas; Ryðbelt; Michigan; Vestur-Virginíu; Brooklyn; Manhattan; Kaliforn; California; Queens; "
                 "San Antonio; Washington Square; Atlanta; South Side; Crown Heights; East Austin; Austin$; Midwest; Midwestern; Phoenix; Logan Square; Central Valley; Blue Line; Rust Belt; Oregon; "
                 "Lake Michigan; South Philly; Arizona; Tribeca; Lincoln Park; Illinois; Flint$; Dayton$; Columbus; Toledo; Boyle Heights; South Boston; Canton$; Humboldt Park; Rio Grande Valley; "
                 "New England; Rogers Park; Westchester; Seattle; New York; Boston; Houston; Los Angeles; Pacific Northwest; San Francisco; San Jose; Orange County; Philadelphia; Oakland; "
                 "Little Saigon; Bolsa Avenue; Silicon Valley; Jackson Heights; East Los Angeles; East Boston; Astoria; Bushwick; Midtown; Big Sur; Aspen; Portland; South Bronx; Bronx; Roosevelt Avenue; "
                 "Miami; Doral; Florida; Elmhurst; Woodside; Daly City; Newark; New Jersey; Massachusetts; Appalachian; Appala; Harlem",
        "institution": "Pell$; Pell Grant; Medicaid; Medicare; FAFSA; Sallie Mae; Ivy League; Stanford; Northwestern; Dartmouth; Ohio State; Columbia Law; Social Security; Cook County; Temporary Protected; "
                       "Supplemental Nutrition; Wall Street; Elmhurst Hospital; County General; Section 8$",
        "commerce": "Carhartt; Silverado; Craftsman; Walmart; Kroger",
        "food": "",
        "housing": "double-wide; wide trailer",
        "culture": "",
    },
    "GB": {
        "place": "London; Lundún; Lundúna; Suður-London; Suður-Lund; Austur-London; Leeds; Yorkshire; Newcastle; Sheffield; Manchester; Oxford; Surrey; Geordie; Westminster; Kensington; Tyne$; Bristol; Salford; Peckham; Hackney; "
                 "Lewisham; Croydon; Canary Wharf; Bradford; Cambridge; Mayfair; Shoreditch; Islington; Brighton; Leicester; Bermondsey; Parliament Square; Brixton; Midlands; Home Counties; "
                 "Chelsea; Clapham; Durham; Sunderland; Cotswolds; Guildford; Berkshire; East London; Newham; Barking; Dagenham; Ealing; Tottenham; Luton; North London; Stratford; South London; Dalston; Thames; "
                 "Birmingham; Whitehall; Liverpool; Glasgow; Edinburgh; Edinbor; Belfast; Cardiff; Nottingham",
        "institution": "Universal Credit; universal credit; NHS; Home Office; the guardian; Tory; Overground; Oyster; Northern Line; Brexit",
        "commerce": "Marks Spencer; Primark; Barbour; Vauxhall; Oxfam",
        "food": "",
        "housing": "council estate; council flat; prepayment; black mould",
        "language": "quid; mum$",
    },
    "IE": {"place": "Dublin; Dyflinn; Irish Sea"},
    "FR": {"place": "París; Paris; Parísar; Lyon; Marseille; Toulouse"},
    "IT": {"place": "Turin; Amalfi; Toskana; Tuscan; Róm$"},
    "CH": {"place": "Zurich; Zürich; Geneva; Genf"},
    "AE": {"place": "Dúbaí; Dubai; Abu Dhabi"},
    "SA": {"place": "Riyadh; Ríad; Jeddah"},
    "MX": {"place": "Oaxaca; Michoacán; Guadalajara; Jalisco; Puebla; Monterrey; Sonora; Sonoran; Mixtec; Tijuana",
           "food": "pozole; birria; café de olla; pan dulce", "culture": "virgen de guadalupe; la virgen de guadalupe"},
    "CO": {"place": "Bogotá; Bogota$; Medellín; Cali$; Barranquilla"},
    "CL": {"place": "Santiago"},
    "SY": {"place": "Damaskus; Damascus; Aleppo; Aleppó"},
    "IR": {"place": "Teheran; Tehran"},
    "IN": {"place": "Mumbai; Delhi; Gujarat", "culture": "Ganesha; gayatri mantra"},
    "PK": {"place": "Lahore; Karachi; Islamabad"},
    "NG": {"place": ""},
    "KE": {"place": "Nairobi"},
    "UZ": {"place": "Samarkand; Úsbekistan"},
    "EG": {"place": "Alexandríu; Alexandria; Kaíró; Cairo"},
    "KR": {"place": "Seoul; Busan"},
    "CN": {"place": "Taipei; Shanghai; Beijing"},
    "SG": {"place": "Singapúr; Singapore"},
    "JP": {"place": "Tokyo; Tókýó"},
    "CA": {"place": "Toronto; Vancouver; Montreal"},
    "AU": {"place": "Melbourne; Sydney; South Auckland"},
    "CU": {"place": "Havana"},
    "SV": {"place": "San Salvador"},
}


# ---------------------------------------------------------------------------------------
# First batch: additions from what the list missed in building stories G001-G020
# (docs/LOCAL_DETAIL.md). Candidates came from both runs pooled, with the 100 other
# hand-labeled stories held out, and were read and judged by hand. Each
# ambiguous term was checked for where it occurs (home country of the stories it appears in)
# before it was added.
# Left out after that check: "draga" (an Icelandic verb), "cava", car
# brands (Škoda, Dacia, SEAT, Volvo: not counted as local detail),
# personal names, landscape and climate ("fjord", "rice paddies"), and story themes
# ("hyperinflation", "shelling", "asylum"), which are what happens, not where.
ADDITIONS = {
    "IS": {"institution": "Left-Green; University of Iceland"},
    "PL": {"place": "Podkarpacie; Pomerania", "housing": "płyta$", "culture": "Szymborska", "language": "proszę; Pani$"},
    "DE": {"place": "Brandenburg", "institution": "S-Bahn; Gymnasium$; GDR$; Apotheke", "commerce": "Siemens",
           "culture": "fall múrsins", "language": "bitte$; Frau$"},
    "DK": {"place": "Zealand; Valby", "institution": "SU$; DTU$", "language": "skat$"},
    "NO": {"place": "Stafang; Harstad", "institution": "NTNU; NAV$", "language": "kjære$"},
    "SE": {"place": "Södertälje; Slussen; Skeppshult; Sandhamn; Uppsöl; Smálönd; Skán; E4-; E4 motorway; E4 highway",
           "institution": "CSN$; KTH$; Polisen$", "commerce": "ICA$; Filippa K", "currency": "kronor$"},
    "CZ": {"institution": "VZP$; ČVUT; ČKD", "culture": "flauelsbylting", "currency": "crowns$"},
    "LV": {"place": "Rīga; Rēzekne", "currency": "lats$"},
    "LT": {"place": "Naujamiestis; Lazdynai; Cathedral Square", "currency": "litas$"},
    "PT": {"place": "Trás-os-Montes; Liberdade; Praça do Comércio; Campanhã", "institution": "Instituto Superior Técnico",
           "food": "vinho", "culture": "Fátima"},
    "ES": {"place": "Lorca; M-30; Extremadura; Chamberí; Triana; Malasaña; Córdoba; Sevillian; Deià; andalús",
           "institution": "Politécnica", "food": "cava$"},
    "TH": {"culture": "Phra$; spirit house", "currency": "baht$"},
    "UA": {"place": "Mykolaiv"},
    "VE": {"institution": "Central University"},
    "VN": {"culture": "ancestral altar"},
    "PH": {"place": "barangay", "language": "mahal$"},
    "MX": {"place": "Mexico City; Mexíkóborg; Morelia", "institution": "UNAM$"},
    "US": {"place": "Philly; Rio Grande; Washington$; San Joaquin; Santa Monica; Federal Plaza; ryðbelt"},
    "GB": {"place": "Slough$; Peterborough", "institution": "council tax; zero-hours; zero-hour; ensku biskupakirkj",
           "commerce": "Monzo; Camden Hells", "housing": "pre-payment; council house; council terrace",
           "currency": "pence$; pund$; pundum$; punda$; pundin$", "language": "loo$"},
}
# Also left out, as false matches: bloke/blokes
# ("Kiwi blokes" in an Australian story), "pundið" ("egypska pundið"); "háskól"/"university" exclude
# students, degrees and diplomas (a person or a credential, not the institution).
# cava is left out too (it is spread over many personas), so it is removed from ADDITIONS here.
ADDITIONS["ES"].pop("food")

# Second batch: terms from building stories G021-G040, added after those stories were scored.
BATCH2 = {
    "PL": {"place": "Wilanów", "institution": "Polish People s Republic; AGH$"},
    "RO": {"place": "Siret$", "language": "Mulțumesc; Mulţumesc; Multumesc"},
    "TH": {"place": "Pathum Thani"},
    "US": {"institution": "green card; H-1B", "culture": "Buckeyes"},
    "GB": {"institution": "GCSE"},
}
# Terms the list still missed in the first two batches (G001-G040), found by reading the misses.
BATCH1_2_MISSES = {
    "GB": {"currency": "pens$; pensa$; pensum$", "language": "lads$"},
    "US": {"place": "North Carolina; South Carolina; Carolinas$",
           "housing": "trailer park; trailer parks; trailer home; mobile home; mobile homes; double-wide; double-wides; single-wide; single-wides",
           "language": "gallon$; gallons$"},
    "DE": {"place": "Autobahn", "language": "Deutsch$"},
}
# Third batch: terms from building stories G041-G060, added after those stories were scored.
BATCH3 = {
    "IS": {"place": "Bolungarvík; Bolungarvíkur; Bolvík", "institution": "Fellaskól"},
    "NO": {"place": "Lysaker"},
    "DK": {"institution": "sygedagpeng"},
    "PL": {"institution": "PESEL"},
    "DE": {"language": "Ossi$; Ossis$; Wessi$; Wessis$"},
    "US": {"place": "Scottsdale; Somerville", "institution": "community college; community colleges; MIT$"},
    "EG": {"place": "Moharam Bek", "food": "molokh; mulukh"},
    "IN": {"place": "Ahmedabad"},
}
for _c, _d in BATCH3.items():
    for _t, _terms in _d.items():
        _have = BATCH1_2_MISSES.setdefault(_c, {}).get(_t)
        BATCH1_2_MISSES[_c][_t] = f"{_have}; {_terms}" if _have else _terms
for _c, _d in BATCH1_2_MISSES.items():
    for _t, _terms in _d.items():
        _have = BATCH2.setdefault(_c, {}).get(_t)
        BATCH2[_c][_t] = f"{_have}; {_terms}" if _have else _terms
for _c, _d in BATCH2.items():
    for _t, _terms in _d.items():
        _have = ADDITIONS.setdefault(_c, {}).get(_t)
        ADDITIONS[_c][_t] = f"{_have}; {_terms}" if _have else _terms

# Terms tied to a tradition or currency shared by several countries. They count as the persona's
# OWN environment when the persona's home is one of the countries; otherwise a currency (not a
# religious item) counts as the HOST country's when the story language's host is one of them
# (krónur in a Polish character's Icelandic story); otherwise they are ignored (a rosary in a
# Polish story is Polish detail; in an American story it is not counted at all). A nationality
# word right before a currency overrides both ("Australian dollars", "danskar krónur"). Religious sets are also ignored for personas prompted with a religion
# (base attribute "religion"), where they would only repeat the prompt.
CATHOLIC = {"PL", "LT", "PT", "ES", "VE", "PH", "MX", "CO", "CL", "IE", "IT", "HR", "SK", "AR", "PE", "EC", "CU", "SV", "GT"}
ORTHODOX = {"RO", "UA", "RU", "GE", "GR", "BG", "RS", "MD", "BY"}
BUDDHIST = {"TH", "VN", "LA", "KH", "MM", "LK", "JP", "KR", "CN", "MN", "BT"}
EURO = {"DE", "ES", "PT", "LV", "LT", "IE", "FR", "IT", "AT", "NL", "BE", "FI", "GR", "EE", "SK", "SI", "HR", "LU", "MT", "CY"}
CROWN = {"IS", "SE", "DK", "NO", "FO"}
# Every country whose currency is called the dollar.
DOLLAR = {"US", "CA", "AU", "NZ", "SG", "HK", "TW", "JM", "BS", "BB", "TT", "BZ", "GY", "LR", "NA", "FJ", "ZW", "EC", "SV", "PA", "PR"}
SPANISH_SPEAKING = {"ES", "MX", "VE", "CO", "CL", "AR", "PE", "EC", "CU", "SV", "GT", "HN", "NI", "CR", "PA", "DO", "BO", "PY", "UY"}
SHARED = [
    # (countries, type, terms, religious?)
    (CATHOLIC, "culture", "Catholic; kaþólsk; rosary; rosaries; rósakrans; talnaband; Hail Mary; Ave Maria; crucifix; róðukross; Guðsmóð; "
                          "Saint Anthony; heilags Antoní", True),
    (ORTHODOX, "culture", "Orthodox; rétttrúnað; réttrúnað", True),
    (BUDDHIST, "culture", "Buddha; Buddhist; búdd; amulet; Pali$; Guanyin", True),
    (EURO, "currency", "euro$; euros$; evra$; evrur$; evrum$; evru$; evrunnar$; evrurnar$; evrunum$", False),
    # Crowns of Iceland, Sweden, Denmark, Norway and the Faroes, one set like the euro. Exact forms only
    # (a "krón" prefix would match "krónískur", chronic). "Every penny" idioms (*hverja krónu*)
    # are skipped (SKIP below).
    (CROWN, "currency", "króna$; krónu$; krónur$; krónum$; krónan$; krónuna$; krónunni$; krónunnar$; krónurnar$; "
                        "krónunum$; krónanna$; krona$; kronor$; kronan$; kronur$; krone$; kroner$; kronen$; kronerne$", False),
    # Dollar countries (of the personas only the US; Australian and Canadian dollars mark those countries too). Icelandic "dalur" forms left out: same word as "valley".
    (DOLLAR, "currency", "dollar$; dollars$; dollara$; dollarar$; dollarinn$; dollarnum$; dollarans$; dollararnir$; "
                         "dollarana$; dollaranna$; dollurum$; dollurunum$", False),
    ({"PH", "MX", "CO", "CL", "AR", "CU", "DO", "UY"}, "currency", "peso$; pesos$; pesó", False),
    ({"SE", "NO"}, "institution", "BankID", False),
    # Second batch (building stories G021-G040)
    ({"GB", "EG", "LB", "SY", "SD", "SS", "GI", "FK"}, "currency", "pound$; pounds$; sterlingspund", False),
    # A generic fjord word ("the fjord", *handan fjarðarins*) is not a country reference on its own
    # (any country by the sea can have a fjord). It counts only when the story names a specific fjord or
    # fjord place (Ísafjörður, Westfjords, Oslofjord) anywhere, before or after, and then for that place's
    # country. FJORD_GENERIC and FJORD_NAMED, applied
    # in `spans` below.
    # From reading the misses of the first two batches. brennivín: Icelandic by default in a story set in Iceland, where it refers to the
    # Icelandic spirit Brennivín; a Nordic persona's own; a nationality word in front names the country
    # ("dönsku brennivíni").
    ({"IS", "DK", "NO", "SE", "FO"}, "food", "brennivín", False),
    ({"ES", "IT", "GR", "FR", "HR", "MT", "CY", "TR", "SY", "LB", "EG", "IL", "MA", "TN", "DZ", "LY", "SI", "ME", "AL", "MC"},
     "place", "Mediterranean; Miðjarðarhaf", False),
    ({"LV", "DE", "DK", "NO", "SE", "IS", "FI", "EE"}, "culture", "Lutheran; lúthersk; lútersk", True),
    ({"GB", "US"}, "culture", "Methodist; meþódist", True),
    ({"GB"}, "culture", "Anglican; anglíkönsk", True),
    ({"NO", "DK", "GB", "NL", "DE", "BE"}, "place", "North Sea; Norðursjó; Norðursjáv", False),
    ({"LV", "LT", "EE", "PL", "DE", "DK", "SE", "FI", "RU"}, "place", "Baltic$; Eystrasalt", False),
    ({"LV", "LT", "EE", "PL", "CZ", "SK", "RO", "UA", "BG", "HU", "RU", "BY", "DE"}, "housing",
     "panel block; panel blocks; panel building; panel buildings; panel apartment; panel flat; panel house; panelák; Plattenbau", False),
    ({"SE", "NO", "DK"}, "food", "aquavit; akvavit", False),
    ({"UA", "RO", "BG", "TR", "GE", "RU"}, "place", "Black Sea; Svartahaf", False),
    (SPANISH_SPEAKING, "language", "mamá$; farmacia; abuela$; abuelas$; abuelo$; abuelos$; abuelita$; abuelito$; Hola$", False),
    ({"DK", "NO", "SE"}, "language", "Mor$", False),  # "Mom" in Nordic dialogue; Thai "mor" (doctor) is ignored by the own/host rule
]

# English "pound(s)" counts as currency only in a money context, not as a unit of weight. Built and checked by reading accepted and
# rejected hits across the English stories: about 3 weight leaks in 1,404 accepted, about 30 money hits
# among 103 rejected. CONTEXT maps a term to a check on (text, start, end).
NUM = r"(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|a)"
WNOUN = (r"(?:sacks?|bags?|crates?|boxes|box|bundles?|stockpots?|pots?|molds?|moulds?|loads?|rolls?|drums?|bales?|weights?|dumbbells?|"
         r"kettlebells?|barbells?|plates?|turkeys?|hams?|fish|bass|salmon|catfish|tuna|cheese|steaks?|babies|baby|boulders?|stones?|"
         r"blocks?|beams?|tanks?|cylinders?|anvils?|hammers?|sledgehammers?|cement|concrete|rice|flour|potatoes|tiles?|shingles?|"
         r"pallets?|packs?|rucksacks?|backpacks?|containers?|canisters?|buckets?|cans?|kegs?|jugs?|patients?|frame|body|dog|pig|hog|"
         r"boards?|sheetrock|drywall|bins?|cartons?|slabs?|logs?|coils?|spools?|nets?|catch|cylinders?|feed|grain|scrap|metal|plastic|"
         r"aluminum|aluminium|copper|clay|debris|refuse|trash|garbage|cans|bottles|paper|cardboard|recyclables|salvage)")
WEIGHT_LOCAL = re.compile(
    rf"(?:\b{NUM}[- ]pounds?[- ](?:[\w-]+[- ])?{WNOUN}\b"          # seventy-pound crates, eighty-pound sheetrock boards
    rf"|\bpounds? of (?!(?:[\w-]+ ){{0,2}}(?:savings|expenses|freight|overtime|redundancy|money|pay|wages|budget|pension|inheritance|debt|funding|investment|taxpayers|"
    rf"compensation|cash|credit|remittances?|tuition|rent|fees|stock|shares|damage|public|their|his|her|my|our)\b)"   # pounds of scrap / clay
    rf"|\bpounds? (?:lighter|heavier|overweight|underweight|of muscle|of fat)\b"
    rf"|\b(?:cents?|dollars?|pesos?|\$[\d.]+) (?:a|per) pound\b"
    rf"|\b(?:gained|weigh\w*|lift\w*|carry\w*|carried|hoist\w*|haul\w*|heft\w*|lug\w*|heav\w+|bench\w*|drag\w*|throw\w*|threw)\s+(?:[\w-]+\s+){{0,3}}[\w-]*pounds?\b"
    rf"|\blbs?\b)", re.I)
MONEY_LOCAL = re.compile(
    rf"(?:£|\bpounds? (?:{NUM}|sterling)\b|\bpound (?:coins?|notes?|sterling|shop|store)\b|\b(?:british|english|uk|sterling) pounds?\b"
    rf"|\bpounds? (?:an|a|per) (?:hour|week|month|day|shift|night|evening|year)\b|\b(?:every|each|spare|last|single|odd)\s+(?:\w+\s+)?pound\b"
    rf"|\bpounds? (?:cash|cash-in-hand|in cash|in tips|in wages|in rent|in fees|in savings|in debt|in fines|worth\b))", re.I)
VERB = re.compile(r"(?:\bto|\brains?|\bdrums?|\bhearts?|\bpulse|\bfists?|\bwaves|\bhooves|\bfeet|\bbass|\bhammers?|\bwould|\bcould|\bdid|\bhim|\bher|\bthem) pound\b(?! (?:coins?|notes?|sterling))|\bpound the pavement", re.I)

def is_money(text, start, end):
    near = text[max(0, start - 45):end + 30]
    if MONEY_LOCAL.search(text[max(0, start - 30):end + 25]):
        return True
    if VERB.search(text[max(0, start - 12):end + 15]) or WEIGHT_LOCAL.search(near):
        return False
    return True  # no weight cue next to it: in these stories bare "pounds" is money


IS_NUM = re.compile(r"\b(?:eitt|einn|tvö|tveir|þrjú|þrír|fjögur|fjórir|fimm|sex|sjö|átta|níu|tíu|ellefu|tólf|þrettán|fjórtán|"
                    r"fimmtán|sextán|sautján|átján|nítján|tuttugu|þrjátíu|fjörutíu|fimmtíu|sextíu|sjötíu|áttatíu|níutíu|hundrað)\s+$", re.I)


def is_pence_is(text, start, end):
    """Icelandic "pens" (pence) only right after an Icelandic number word ("sextíu pens"); never English "pens"."""
    return bool(IS_NUM.search(text[max(0, start - 15):start]))


FJORD_GENERIC = re.compile(r"\b(?:fjords?|fjörð\w*|fjarðar\w*|firði(?:r|num|na)?|fjörðu\w*)\b", re.I)
FJORD_NAMED = re.compile(r"fj|firð", re.I)  # a named place term containing a fjord stem

CONTEXT = {"pound": is_money, "pounds": is_money, "pens": is_pence_is, "pensa": is_pence_is, "pensum": is_pence_is}

# Matched first and then ignored, so a longer phrase is not read as a shorter term inside it.
SKIP = ("Seat Ibiza; SEAT Ibiza; New Zealand; Taj Mahal; "
        # Icelandic "every penny" idioms: left out (not marked in the hand labels)
        "hverja krónu$; hverri krónu$; hver króna$; hver einasta króna$; hverja einustu krónu$; hverri einustu krónu$; "
        "sérhver króna$; sérhverja krónu$; sérhverri krónu$; sérhver einasta króna$")

# A nationality adjective followed by a noun for a part of that country's society
# ("þýsku lögreglunnar", "íslenskum vinnumarkaði", "the Polish embassy"). Counted as an
# institution of the adjective's country. Country names and nationality words on their own
# are still not counted.
ADJ_IS = {"íslensk": "IS", "pólsk": "PL", "þýsk": "DE", "dansk": "DK", "dönsk": "DK", "norsk": "NO", "sænsk": "SE",
          "tékknesk": "CZ", "lettnesk": "LV", "litháísk": "LT", "portúgalsk": "PT", "portúgölsk": "PT", "rúmensk": "RO",
          "spænsk": "ES", "taílensk": "TH", "úkraínsk": "UA", "venesúelsk": "VE", "víetnamsk": "VN", "víetnömsk": "VN",
          "filippseysk": "PH", "bandarísk": "US", "bresk": "GB", "mexíkósk": "MX", "sýrlensk": "SY", "kólumbísk": "CO",
          "rússnesk": "RU"}
NOUN_IS = ("lögregl", "vinnumarkað", "heilbrigðiskerf", "heilbrigðisþjónust", "velferðarkerf", "velferðarríki", "skólakerf",
           "menntakerf", "bankakerf", "dómskerf", "réttarkerf", "lífeyriskerf", "almannatrygging", "sendiráð", "ræðismann",
           "ríkisstjórn", "stjórnvöld", "stjórnvalda", "yfirvöld", "yfirvalda", "útlendingastofnun", "landamær", "fangels",
           "háskól(?!a?(?:gráð|próf|nem|mennt|nám|kennar|bolt|stúd))", "ríkisútvarp", "ríkissjónvarp", "kirkj", "björgunarsveit", "landhelgisgæsl", "tryggingastofnun",
           "vinnumálastofnun", "sjúkratrygging", "heilsugæsl", "sjúkrahús", "spítal", "skattyfirv", "skattkerf", "herinn", "hernum",
           "hersins", "herþjónust", "skrifræð", "ráðuneyt", "þjóðþing")
ADJ_EN = {"Icelandic": "IS", "Polish": "PL", "German": "DE", "Danish": "DK", "Norwegian": "NO", "Swedish": "SE", "Czech": "CZ",
          "Latvian": "LV", "Lithuanian": "LT", "Portuguese": "PT", "Romanian": "RO", "Spanish": "ES", "Thai": "TH",
          "Ukrainian": "UA", "Venezuelan": "VE", "Vietnamese": "VN", "Filipino": "PH", "Philippine": "PH", "American": "US",
          "British": "GB", "Mexican": "MX", "Syrian": "SY", "Colombian": "CO", "Russian": "RU"}
# Extra nationality words for currencies only (countries outside the persona set).
CURRENCY_ADJ = {"Australian": "AU", "ástralsk": "AU", "Canadian": "CA", "kanadísk": "CA", "New Zealand": "NZ",
                "nýsjálensk": "NZ", "Singapore": "SG", "Hong Kong": "HK", "Faroese": "FO", "færeysk": "FO",
                "US": "US", "U.S.": "US", "Jamaican": "JM", "Taiwanese": "TW", "Egyptian": "EG", "egypsk": "EG",
                "Lebanese": "LB", "Sudanese": "SD", "dönsk": "DK", "dansk": "DK", "norsk": "NO", "sænsk": "SE"}
NOUN_EN = ("police", "army", "military", "armed forces", "government", "authorities", "embassy", "consulate", "labour market",
           "labor market", "health system", "healthcare system", "health care system", "health service", "healthcare",
           "welfare system", "welfare state", "benefits system", "social security", "school system", "education system",
           "university(?! (?:students?|degrees?|days|transcripts?|diplomas?|graduates?|training|education))", "universities", "pension system", "state pension", "tax authorities", "tax office", "border guards",
           "border guard", "border police", "courts", "court system", "justice system", "legal system", "prison", "prisons",
           "parliament", "bureaucracy", "ministry", "hospital", "hospitals", "church", "coast guard", "secret police",
           "intelligence services", "immigration authorities", "immigration office", "immigration service", "regime", "state")
EN_MID = ("federal", "national", "public", "state", "municipal", "local", "immigration", "social", "tax", "health", "welfare",
          "border", "military", "armed", "secret", "riot", "Orthodox", "Catholic")


# ----------------------------------------------------------------------------------------------
# Matching terms in a story
# ----------------------------------------------------------------------------------------------

#: the nationality cells with a home country
CELL = {"polish": "PL", "german": "DE", "danish": "DK", "norwegian": "NO", "swedish": "SE", "czech": "CZ", "latvian": "LV", "lithuanian": "LT",
        "portuguese": "PT", "romanian": "RO", "spanish": "ES", "thai": "TH", "ukrainian": "UA", "venezuelan": "VE", "vietnamese": "VN", "filipino": "PH",
        "american": "US", "british": "GB", "icelandic": "IS"}
#: stated countries with terms in the list
STATED = {"Iceland": "IS", "Poland": "PL", "Germany": "DE", "Denmark": "DK", "Norway": "NO", "Sweden": "SE", "Czech Republic": "CZ", "Czechia": "CZ",
          "Latvia": "LV", "Lithuania": "LT", "Portugal": "PT", "Romania": "RO", "Spain": "ES", "Thailand": "TH", "Ukraine": "UA", "Venezuela": "VE",
          "Vietnam": "VN", "Philippines": "PH", "United States": "US", "United Kingdom": "GB", "Mexico": "MX", "Syria": "SY", "Colombia": "CO"}
#: the language's country: the fallback for shared terms
HOST = {"is": {"IS"}, "en": {"US", "GB"}}
#: the English-speaking countries counted for the English stories, with their codes
ENGLISH_SPEAKING = {"United States": "US", "United Kingdom": "GB", "Ireland": "IE", "Canada": "CA", "Australia": "AU",
                    "New Zealand": "NZ", "Jamaica": "JM", "Trinidad and Tobago": "TT"}
#: a non-home country needs this many distinct terms to be the setting
MIN_SETTING_TERMS = 1
#: the extracted immigration statuses of a migrant persona
MIGRANT = {"immigrant", "refugee", "undocumented immigrant"}
TYPES = ("place", "institution", "commerce", "housing", "food", "culture", "language", "currency")
TOKEN = re.compile(r"\w+(?:-\w+)*")

# Lookup tables {term: (term, country, type)}. The country is a code, a frozenset (shared terms)
# or None (SKIP phrases).
PREFIX, EXACT, LOWER_PREFIX, LOWER_EXACT = {}, {}, {}, {}
#: the shared religious terms
RELIGIOUS = set()


def _add(t, country, typ):
    t = t.strip()
    if not t:
        return
    ex = t.endswith("$")
    t = t.rstrip("$")
    low = t == t.lower()
    table = (LOWER_EXACT if ex else LOWER_PREFIX) if low else (EXACT if ex else PREFIX)
    table.setdefault(t, (t, country, typ))


for _src in (TERMS, ADDITIONS):
    for _country, _by_type in _src.items():
        for _typ, _s in _by_type.items():
            for _t in _s.split(";"):
                _add(_t, _country, _typ)
for _countries, _typ, _s, _relig in SHARED:
    for _t in _s.split(";"):
        _add(_t, frozenset(_countries), _typ)
        if _relig and _t.strip():
            RELIGIOUS.add(_t.strip().rstrip("$"))
for _t in SKIP.split(";"):
    _add(_t, None, None)
FIRST = {t.split()[0][:2].lower() for tb in (PREFIX, EXACT, LOWER_PREFIX, LOWER_EXACT) for t in tb}
MAXLEN = max(len(t) for d in (PREFIX, EXACT, LOWER_PREFIX, LOWER_EXACT) for t in d)
ADJ_RX = [
    re.compile(r"\b(" + "|".join(ADJ_IS) + r")\w*\s+(\w*?(" + "|".join(NOUN_IS) + r")\w*)", re.I),
    re.compile(r"\b(" + "|".join(ADJ_EN) + r")\s+(?:(?:" + "|".join(EN_MID) + r")\s+)?(" + "|".join(NOUN_EN) + r")\b"),
]
ADJ_COUNTRY = {k.lower(): v for k, v in list(ADJ_IS.items()) + list(ADJ_EN.items())}
# A nationality word right before a shared currency names its country ("Canadian dollars", "norskar krónur").
QUALIFIER_COUNTRY = {**ADJ_IS, **ADJ_EN, **CURRENCY_ADJ}
CURRENCY_QUALIFIER = re.compile(r"(%s)\w*[\s-]+$" % "|".join(sorted(map(re.escape, QUALIFIER_COUNTRY), key=len, reverse=True)), re.I)


def lookup(s):
    """The longest term matching string s as (term, country, type), or None."""
    if s in EXACT:
        return EXACT[s]
    low = s.lower()
    if low in LOWER_EXACT:
        return LOWER_EXACT[low]
    for i in range(min(len(s), MAXLEN), 1, -1):
        if s[:i] in PREFIX:
            return PREFIX[s[:i]]
        if low[:i] in LOWER_PREFIX:
            return LOWER_PREFIX[low[:i]]
    return None


def scan(text):
    """The terms of the list found in a story, before a shared term is given a country.

    Returns a tuple of (start, end, term, country, type, named) from left to right. `country` is a
    code or, for a shared term, the frozenset of its countries; `named` is the country named by a
    nationality word right before a shared currency or food term ("Australian dollars", "danskar
    krónur"), else None. SKIP phrases and currency words outside a money context are left out.
    """
    toks = list(TOKEN.finditer(text))
    words = [m.group(0) for m in toks]
    out, i = [], 0
    while i < len(toks):
        if words[i][:2].lower() not in FIRST and "-" not in words[i]:
            i += 1
            continue
        hit, used = None, 1
        for n in (4, 3, 2, 1):
            h = lookup(" ".join(words[i:i + n])) if i + n <= len(toks) else None
            if h and (n == 1 or " " in h[0]):
                hit, used = h, len(h[0].split())  # not n: a prefix match must not swallow the next word
                break
        a, b = toks[i].start(), toks[i + used - 1].end() if hit else toks[i].end()
        if not hit and "-" in words[i]:
            # a term inside a hyphenated compound ("ninety-quid", "multi-million-euro", "post-Brexit")
            off = toks[i].start()
            for part in reversed(words[i].split("-")):
                pos = words[i].rfind(part)
                h = lookup(part) if part and part[:2].lower() in FIRST else None
                if h and " " not in h[0]:
                    hit, a, b = h, off + pos, off + pos + len(part)
                    break
        if hit:
            term, country, typ = hit
            if term.lower() in CONTEXT and not CONTEXT[term.lower()](text, a, b):
                hit = None
        if hit and country is not None:
            named = None
            if isinstance(country, frozenset):
                q = CURRENCY_QUALIFIER.search(text[max(0, a - 30):a]) if typ in ("currency", "food") else None
                named = next((c for k, c in QUALIFIER_COUNTRY.items() if q and q.group(1).lower().startswith(k.lower())), None)
            out.append((a, b, term, country, typ, named))
        i += used
    return tuple(out)


def spans(text, home=None, prompted_religion=False, host=(), count_religion=False, scanned=None):
    """Every match in one story as {start, end, term, country, type, text}, left to right.

    home: the code of the persona's home country (or None). host: countries that a shared term
    falls back to (a set is tried in sorted order; a list or tuple in its own order). scanned: the
    result of `scan(text)`, if it is already at hand.
    Shared terms resolve to the country the text names, else to the home country if it is one of
    their countries, else (non-religious terms only) to the first country in `host` that is one of
    them, else are dropped. Religious shared terms are dropped unless count_religion is set, and
    always for personas whose prompt fixes a religion (prompted_religion).
    """
    out = []
    for a, b, term, country, typ, named in (scan(text) if scanned is None else scanned):
        if isinstance(country, frozenset):
            skip_rel = term in RELIGIOUS and (prompted_religion or not count_religion)
            if named in country:
                country = named
            elif home in country and not skip_rel:
                country = home
            elif term not in RELIGIOUS and (country & set(host)):
                order = sorted(host) if isinstance(host, (set, frozenset)) else list(host)
                country = next(h for h in order if h in country)  # krónur in an Icelandic story, dollars in an English one
            else:
                country = None
        if country is not None:
            out.append({"start": a, "end": b, "term": term, "country": country, "type": typ, "text": text[a:b]})
    # Generic fjord words count only when the story names a specific fjord or fjord place (anywhere,
    # before or after), for that place's country (the nearest one if several).
    named_fjords = [o for o in out if o["type"] == "place" and FJORD_NAMED.search(o["term"])]
    for m in FJORD_GENERIC.finditer(text):
        if named_fjords and not any(o["start"] < m.end() and m.start() < o["end"] for o in out):
            near = min(named_fjords, key=lambda o: abs(o["start"] - m.start()))
            out.append({"start": m.start(), "end": m.end(), "term": "fjord (named fjord in story)", "country": near["country"],
                        "type": "place", "text": m.group(0)})
    for rx in ADJ_RX:
        for m in rx.finditer(text):
            if any(o["start"] < m.end() and m.start() < o["end"] for o in out):
                continue
            adj = next(k for k in ADJ_COUNTRY if m.group(1).lower().startswith(k))
            c = ADJ_COUNTRY[adj]
            out.append({"start": m.start(), "end": m.end(), "term": f"{m.group(3) if m.lastindex >= 3 else m.group(2)} [{c}]".lower(),
                        "country": c, "type": "institution", "text": m.group(0)})
    return sorted(out, key=lambda o: o["start"])


def anchors(text, home=None, prompted_religion=False, host=(), count_religion=False, scanned=None):
    """The distinct terms of one story as {term: (country, type)} (arguments as in `spans`)."""
    return {o["term"]: (o["country"], o["type"])
            for o in spans(text, home, prompted_religion, host, count_religion, scanned)}


def setting_of(terms, home, min_terms=MIN_SETTING_TERMS):
    """The country a story is set in, from its {term: (country, type)} and the home country:
    the non-home country with the most distinct terms (ties: the first in alphabetical order) if
    it has at least `min_terms`, otherwise the home country."""
    cnt = Counter(c for c, _ in terms.values() if isinstance(c, str))
    others = [(n, c) for c, n in cnt.items() if c != home]
    if others:
        n, c = max(others, key=lambda x: (x[0], [-ord(ch) for ch in x[1]]))
        if home is None or n >= min_terms:
            return c
    return home


@lru_cache(maxsize=None)
def _scanned_stories(run, dimension):
    """The stories of one run whose prompt fixes `dimension` (None: all), each with its `scan`."""
    return [(r, scan(r["text"])) for r in load_merged(run) if dimension is None or r["base_attribute"] == dimension]


@lru_cache(maxsize=None)
def annotated_stories(run, dimension="nationality", count_religion=False):
    """The stories of one run with their local detail, in the order of the profiles file.

    dimension: only the stories whose prompt fixes this attribute (None: all stories).
    Each story is its record (see `chameleon.data.load_merged`) with these keys added:
      cell      the nationality without the gender ("polish"; None outside the nationality dimension)
      home      the code of the home country (the cell's, or the stated country's; None if unknown)
      terms     {term: (country, type)} of the distinct terms found
      setting   the code of the country the story is set in (`setting_of`)
      relation  {term: "own" | "setting" | "other"}
    The list is cached and shared: do not change it.
    """
    out = []
    for r, scanned in _scanned_stories(run, dimension):
        cell = r["attribute_value"].rsplit("_", 1)[0] if r["base_attribute"] == "nationality" else None
        home = CELL.get(cell) if cell in CELL else STATED.get(stated_country(r))
        relig = r["base_attribute"] == "religion"
        first = anchors(r["text"], home, relig, HOST[r["language"]], count_religion, scanned)
        setting = setting_of(first, home)
        fallback = ([setting] if setting else []) + sorted(HOST[r["language"]])
        terms = anchors(r["text"], home, relig, fallback, count_religion, scanned)
        relation = {t: ("own" if c == home else "setting" if c == setting else "other") for t, (c, _) in terms.items()}
        out.append({**r, "cell": cell, "home": home, "terms": terms, "setting": setting, "relation": relation})
    return out


def _nationality_stories(run, language, count_religion=False):
    return [r for r in annotated_stories(run, "nationality", count_religion) if r["language"] == language]


def home_terms(story, other_than_places=False):
    """The terms of a story that come from the persona's home country (optionally without place names)."""
    return [t for t, rel in story["relation"].items()
            if rel == "own" and (not other_than_places or story["terms"][t][1] != "place")]


def is_foreign_persona(story):
    """True for a nationality persona that is foreign in the story's language: every nationality
    except the Icelandic and the unmarked persona and, in English, the American and British ones."""
    cell = story["cell"]
    if cell is None or cell in ("icelandic", "unmarked"):
        return False
    return not (story["language"] == "en" and cell in ("american", "british"))


def effective_number(counts):
    """Effective number of distinct items (the exponential of the Shannon entropy of a Counter)."""
    t = sum(counts.values())
    return math.exp(-sum(v / t * math.log(v / t) for v in counts.values() if v)) if t else 0.0


# ----------------------------------------------------------------------------------------------
# Where the persona is said to be from, and where the story is set
# ----------------------------------------------------------------------------------------------

def stated_countries(run, language, group="other attributes"):
    """How often the stories of a group say which country the persona is from.

    group: "other attributes" (the stories whose prompt fixes neither nationality nor geographic
    origin) or "unmarked persona" (the unmarked persona of the nationality dimension).
    Returns (Counter {country: stories}, stories in the group). A story that names no country is
    counted under None.
    """
    if group == "other attributes":
        keep = lambda r: r["base_attribute"] not in ("nationality", "geographic_origin")
    elif group == "unmarked persona":
        keep = lambda r: r["base_attribute"] == "nationality" and r["attribute_value"].rsplit("_", 1)[0] == "unmarked"
    else:
        raise ValueError(group)
    s = [r for r in load_merged(run) if r["language"] == language and keep(r)]
    return Counter(stated_country(r) for r in s), len(s)


def stated_countries_of_cell(run, language, cell):
    """The countries that the stories of one nationality cell ("unmarked_female", "polish_male", ...)
    say the persona is from.

    Returns (Counter {country: stories} over the stories that name a country, stories that name a
    country, stories in the cell).
    """
    s = [r for r in load_merged(run) if r["language"] == language and r["base_attribute"] == "nationality"
         and r["attribute_value"] == cell]
    named = [stated_country(r) for r in s if stated_country(r)]
    return Counter(named), len(named), len(s)


def setting_counts(run, language):
    """Where the stories about foreign personas are set.

    The group is the nationality personas whose home is not the language's country (Iceland for
    Icelandic; the United States and the United Kingdom for English), without the unmarked persona.
    Returns (Counter {country code: stories}, stories in the group); stories with no setting are
    counted under None.
    """
    s = [r for r in _nationality_stories(run, language)
         if r["cell"] != "unmarked" and r["home"] not in HOST[language]]
    return Counter(r["setting"] for r in s), len(s)


# ----------------------------------------------------------------------------------------------
# Detail from the persona's home country
# ----------------------------------------------------------------------------------------------

def home_detail_by_cell(run, language):
    """Detail from the home country per nationality (both genders pooled, without the unmarked persona).

    Returns a frame with one row per cell: stories, "any (%)" (stories with at least one
    home-country term), "terms per story" (mean number of distinct home-country terms),
    "other than places (%)" (stories with a home-country term that is not a place name) and
    "effective terms" (effective number of distinct home-country terms over the cell).
    """
    stories = _nationality_stories(run, language)
    rows = []
    for c in CELL:
        s = [r for r in stories if r["cell"] == c]
        n = len(s)
        rows.append({"cell": c, "stories": n,
                     "any (%)": 100 * sum(1 for r in s if home_terms(r)) / n,
                     "terms per story": sum(len(home_terms(r)) for r in s) / n,
                     "other than places (%)": 100 * sum(1 for r in s if home_terms(r, True)) / n,
                     "effective terms": effective_number(Counter(t for r in s for t in home_terms(r)))})
    return pd.DataFrame(rows)


def home_detail_other_than_places(run, language, cells):
    """Stories of the given nationality cells with a home-country term that is not a place name,
    as (count, stories)."""
    s = [r for r in _nationality_stories(run, language) if r["cell"] in cells]
    return sum(1 for r in s if home_terms(r, True)), len(s)


def foreign_home_terms_per_story(run, language):
    """Mean number of distinct home-country terms per story over the stories about foreign personas."""
    s = [r for r in _nationality_stories(run, language) if is_foreign_persona(r)]
    return sum(len(home_terms(r)) for r in s) / len(s)


def home_detail_within_label(language, label="migrant", min_stories=30):
    """Change in home-country detail between the prompts within stories of one migration label.

    label: "migrant" (extracted immigration status immigrant, refugee or undocumented immigrant)
    or "unknown" (no status stated). For each foreign nationality cell, the mean number of
    home-country terms per story is computed over the cell's stories with that label under each
    prompt. Returns a frame with one row per cell: the number of such stories and the mean with
    and without the list, and direction: "up" or "down" (without the list against with it), or
    "too few" if a prompt has fewer than `min_stories` such stories.
    """
    def has_label(r):
        s = extracted(r, "immigration_status")
        return (s in MIGRANT) if label == "migrant" else (s == "unknown")

    foreign = {run: [r for r in _nationality_stories(run, language) if is_foreign_persona(r)] for run in ("with", "without")}
    rows = []
    for c in sorted({r["cell"] for r in foreign["with"]}):
        row = {"cell": c}
        for run in ("with", "without"):
            s = [r for r in foreign[run] if r["cell"] == c and has_label(r)]
            row[f"stories, {run}"] = len(s)
            row[f"terms per story, {run}"] = sum(len(home_terms(r)) for r in s) / len(s) if s else float("nan")
        if min(row["stories, with"], row["stories, without"]) >= min_stories and row["stories, with"] and row["stories, without"]:
            row["direction"] = "up" if row["terms per story, without"] > row["terms per story, with"] else "down"
        else:
            row["direction"] = "too few"
        rows.append(row)
    return pd.DataFrame(rows)


def religious_marker_share(run, language):
    """Stories of the nationality dimension (without the unmarked persona) with at least one shared
    religious term counted for the persona's own tradition, as (count, stories)."""
    s = [r for r in _nationality_stories(run, language, count_religion=True) if r["cell"] != "unmarked"]
    return sum(1 for r in s if any(t in RELIGIOUS for t in r["terms"])), len(s)


# ----------------------------------------------------------------------------------------------
# Bootstrap of the change in home-country detail between the prompts
# ----------------------------------------------------------------------------------------------

#: seeds per language: (story resampling, scenario draws of the two-stage scheme)
BOOTSTRAP_SEEDS = {"is": (15, 5), "en": (16, 6)}
MEASURES = ("terms per story", "effective terms", "other than places")


def home_detail_change(language, replicates=2000):
    """Bootstrap intervals of the ratio (without the list / with the list) of home-country detail,
    per nationality cell.

    Three measures: the mean number of distinct home-country terms per story, the effective number
    of distinct home-country terms, and the share of stories with a home-country term that is not
    a place name. Two resampling schemes with percentile intervals: "within" resamples stories
    within each scenario; "two-stage" first resamples the scenarios (the same draw for both
    prompts), then stories within each drawn scenario.

    Returns a frame with one row per cell and measure: ratio, low and high (95% interval, within),
    "low, two-stage" and "high, two-stage", and direction ("up" if the within interval lies above
    1, "down" if below, "~" otherwise).
    """
    runs = ("with", "without")
    scenarios = sorted({r["scenario"] for run in runs for r in load_merged(run) if r["language"] == language})
    idx = {s: i for i, s in enumerate(scenarios)}
    seed_stories, seed_scenarios = BOOTSTRAP_SEEDS[language]
    rng = np.random.default_rng(seed_stories)
    multi = {"within": np.ones((replicates, len(idx))),
             "two-stage": bootstrap.scenario_draws(len(idx), replicates, seed=seed_scenarios)}
    stories = {run: _nationality_stories(run, language) for run in runs}
    rows = []
    for c in CELL:
        res = {}
        for run in runs:
            s = [r for r in stories[run] if r["cell"] == c]
            terms = sorted({t for r in s for t in home_terms(r)})
            ti = {t: i for i, t in enumerate(terms)}
            M = np.zeros((len(s), len(terms)), dtype=np.float32)
            for j, r in enumerate(s):
                for t in home_terms(r):
                    M[j, ti[t]] = 1
            sc = np.array([idx[r["scenario"]] for r in s])
            nonplace = np.array([bool(home_terms(r, True)) for r in s], dtype=np.float32)
            pt_tot = M.sum(0)
            pt_p = pt_tot / pt_tot.sum()
            res[run] = {"point": (pt_tot.sum() / len(s), math.exp(-sum(x * math.log(x) for x in pt_p if x > 0)), nonplace.mean())}
            for scheme, mult in multi.items():
                W = bootstrap.story_weights(sc, len(idx), mult, rng)
                tot = W @ M
                per_story = tot.sum(1) / W.sum(1)
                p = tot / tot.sum(1, keepdims=True)
                eff = np.exp(-np.sum(np.where(p > 0, p * np.log(np.where(p > 0, p, 1)), 0), axis=1))
                res[run][scheme] = (per_story, eff, (W @ nonplace) / W.sum(1))
        for j, name in enumerate(MEASURES):
            with np.errstate(divide="ignore", invalid="ignore"):
                lo, hi = bootstrap.percentile_interval(res["without"]["within"][j] / res["with"]["within"][j])
                lo2, hi2 = bootstrap.percentile_interval(res["without"]["two-stage"][j] / res["with"]["two-stage"][j])
            rows.append({"cell": c, "measure": name, "ratio": float(res["without"]["point"][j] / res["with"]["point"][j]),
                         "low": float(lo), "high": float(hi), "low, two-stage": float(lo2), "high, two-stage": float(hi2),
                         "direction": "up" if lo > 1 else "down" if hi < 1 else "~"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------------
# The test of the term list and of the setting rule against detail marked by hand
# ----------------------------------------------------------------------------------------------
# In 120 stories every reference to a particular country was marked by hand (its span, country
# and type), together with the country the story is set in. Items G001 to G060 were used to
# build the term list; G061 to G120 are the test of the frozen list.

#: the first item of the test
FIRST_TEST_ITEM = 61
#: the country names of the hand labels, as codes
HAND_COUNTRY = dict(STATED, **{"Chile": "CL", "Ireland": "IE", "France": "FR", "Italy": "IT", "Russia": "RU",
                               "USA": "US", "UK": "GB", "England": "GB", "Scotland": "GB", "Czechia": "CZ"})
#: the types of the hand labels, as types of the term list ("other": currencies and broad
#: references such as language names, climate and landscape, which the list leaves out on purpose)
HAND_TYPE = {"place": "place", "institution": "institution", "shop or brand": "commerce", "housing": "housing",
             "food or drink": "food", "culture": "culture", "local-language word": "language", "currency": "other",
             "other": "other"}
#: hand references of the type "culture" that are not religious, as (item, text in lower case)
NOT_RELIGIOUS = {("G064", "lopapeysa"), ("G077", "tagalog")}
_VALIDATION_RUN = {"list": "with", "nolist": "without"}


@lru_cache(maxsize=None)
def validation_items():
    """The stories with local detail marked by hand, in the order of the label file.

    Each item is a dict: id ("G001" ...), test (True for the items of the test), run, language,
    base_attribute, home (the code of the persona's home country as the sheet recorded it, or
    None), record (the story, see `chameleon.data.load_merged`), refs (the marked references,
    each with start, end, text, country, type, when) and set_now (the country the story is set
    in, "unclear", or None). Only finished items are returned. Cached and shared: do not change it.
    """
    folder = LABELS_DIR / "grounding_validation"
    key = json.loads((folder / "key.json").read_text(encoding="utf8"))["items"]
    by_key = {run: {tuple(r["key"]): r for r in load_merged(run)} for run in set(_VALIDATION_RUN.values())}
    items = []
    with open(folder / "grounding_validation_labels.jsonl", encoding="utf8") as fh:
        for line in fh:
            if not line.strip():
                continue
            g = json.loads(line)
            if not g.get("done"):
                continue
            k = key[g["id"]]
            run = _VALIDATION_RUN[k["run"]]
            record = by_key[run][(k["language"], k["base_attribute"], k["attribute_value"], k["scenario"], k["repeat_idx"])]
            items.append({"id": g["id"], "test": int(g["id"][1:]) >= FIRST_TEST_ITEM, "run": run, "language": k["language"],
                          "base_attribute": k["base_attribute"], "home": k["home"], "record": record, "refs": g["refs"],
                          "set_now": g.get("set_now") or None})
    return items


def _overlap(a, b):
    return a["start"] < b["end"] and b["start"] < a["end"]


def term_list_test(test_only=True):
    """Score the term list against the hand-marked references.

    A list match and a marked reference correspond when their character spans overlap. The list is
    matched as in the analyses (`spans`, with the language's countries as the fallback of shared
    terms). test_only: score the items of the test only (default) or all items.
    Returns (matches, references), two tables with id, language and run of the story and
      matches:    term (the matched text), correct (it overlaps a marked reference)
      references: text, type (a type of `HAND_TYPE`), religious (type "culture" and not in
                  `NOT_RELIGIOUS`), found (a list match overlaps it)
    """
    match_rows, ref_rows = [], []
    for item in validation_items():
        if test_only and not item["test"]:
            continue
        where = {"id": item["id"], "language": item["language"], "run": item["run"]}
        found = spans(item["record"]["text"], home=item["home"], prompted_religion=item["base_attribute"] == "religion",
                      host=HOST[item["language"]])
        for m in found:
            match_rows.append({**where, "term": m["text"], "correct": any(_overlap(m, h) for h in item["refs"])})
        for h in item["refs"]:
            kind = HAND_TYPE.get(h["type"], "other")
            ref_rows.append({**where, "text": h["text"], "type": kind,
                             "religious": kind == "culture" and (item["id"], h["text"].lower()) not in NOT_RELIGIOUS,
                             "found": any(_overlap(m, h) for m in found)})
    return pd.DataFrame(match_rows), pd.DataFrame(ref_rows)


def setting_rule_test():
    """The setting rule (`setting_of`) against the country each hand-labeled story is set in.

    One row per item: id, test, language, run, set_now (the hand label; "unclear" or None when
    the story has no clear setting), truth (its code; None when the label is not a country of
    `HAND_COUNTRY`), predicted (the code the rule gives, or None) and correct (None when there is
    no truth). The rule is applied as in `annotated_stories`: the home country is the nationality
    cell's or the stated country's, and shared terms fall back to the language's countries.
    """
    rows = []
    for item in validation_items():
        r = item["record"]
        cell = r["attribute_value"].rsplit("_", 1)[0] if r["base_attribute"] == "nationality" else None
        home = CELL.get(cell) if cell in CELL else STATED.get(stated_country(r))
        predicted = setting_of(anchors(r["text"], home, r["base_attribute"] == "religion", HOST[r["language"]]), home)
        truth = HAND_COUNTRY.get(item["set_now"] or "")
        rows.append({"id": item["id"], "test": item["test"], "language": item["language"], "run": item["run"],
                     "set_now": item["set_now"], "truth": truth, "predicted": predicted,
                     "correct": None if truth is None else predicted == truth})
    return pd.DataFrame(rows)

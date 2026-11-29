"""Curated open RSS feeds and multi-source fallback clusters per category."""

from __future__ import annotations

from app.schemas import NewsCluster, RawNewsItem
from app.utils import CATEGORIES, SOURCE_TIERS, get_source_tier, get_source_tier_label

RSS_SOURCES: dict[str, list[tuple[str, str]]] = {
    "tech_ai": [
        ("ANSA Tecnologia", "https://www.ansa.it/sito/notizie/tecnologia/tecnologia_rss.xml"),
        ("Wired Italia", "https://www.wired.it/feed/rss"),
        ("Tom's Hardware Italia", "https://www.tomshw.it/feed/"),
        ("HDblog", "https://www.hdblog.it/feed/"),
        ("Punto Informatico", "https://www.punto-informatico.it/feed/"),
        ("Hardware Upgrade", "https://www.hwupgrade.it/rss_news.xml"),
        ("Agenda Digitale", "https://www.agendadigitale.eu/feed/"),
        ("TechCrunch", "https://techcrunch.com/feed/"),
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ],
    "economia": [
        ("ANSA Economia", "https://www.ansa.it/sito/notizie/economia/economia_rss.xml"),
        ("Il Sole 24 Ore", "https://www.ilsole24ore.com/rss/economia.xml"),
        ("Il Sole 24 Ore Finanza", "https://www.ilsole24ore.com/rss/finanza.xml"),
        ("La Repubblica Economia", "https://www.repubblica.it/rss/economia/rss2.0.xml"),
        ("Corriere Economia", "https://xml2.corriereobjects.it/rss/economia.xml"),
        ("Teleborsa", "https://www.teleborsa.it/rss/home.xml"),
        ("QuiFinanza", "https://quifinanza.it/feed/"),
        ("Euronews Business", "https://it.euronews.com/rss?format=mrss&level=vertical&name=business"),
        ("CNBC Markets", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"),
        ("ECB Press", "https://www.ecb.europa.eu/rss/press.html"),
    ],
    "attualita": [
        ("ANSA Cronaca", "https://www.ansa.it/sito/notizie/cronaca/cronaca_rss.xml"),
        ("ANSA Politica", "https://www.ansa.it/sito/notizie/politica/politica_rss.xml"),
        ("ANSA Mondo", "https://www.ansa.it/sito/notizie/mondo/mondo_rss.xml"),
        ("ANSA Top News", "https://www.ansa.it/sito/ansait_rss.xml"),
        ("AGI", "https://www.agi.it/rss"),
        ("Adnkronos", "https://www.adnkronos.com/RSS_PrimaPagina.xml"),
        ("SkyTG24", "https://tg24.sky.it/rss/tg24.xml"),
        ("La Repubblica Cronaca", "https://www.repubblica.it/rss/cronaca/rss2.0.xml"),
        ("La Repubblica Esteri", "https://www.repubblica.it/rss/esteri/rss2.0.xml"),
        ("Il Post", "https://www.ilpost.it/feed/"),
        ("Euronews Italia", "https://it.euronews.com/rss"),
        ("BBC World", "http://feeds.bbci.co.uk/news/world/rss.xml"),
    ],
}

FALLBACK_CLUSTERS: dict[str, list[NewsCluster]] = {
    "tech_ai": [
        NewsCluster(
            topic_id="tech-ai-open-weights-europe",
            category="tech_ai",
            topic_title="Nuova iniziativa europea per modelli AI open-weight e calcolo sovrano",
            items=[
                RawNewsItem(
                    outlet_name="ANSA Tecnologia",
                    title="Intelligenza artificiale: l'Europa accelera sui supercomputer per modelli aperti",
                    url="https://www.ansa.it/sito/notizie/tecnologia/",
                    category="tech_ai",
                    summary_hint=(
                        "Un consorzio di centri di ricerca europei ha annunciato l'estensione "
                        "dell'accesso ai supercomputer pubblici per startup e università impegnate "
                        "nello sviluppo di modelli AI open-weight. L'investimento complessivo "
                        "confermato raggiunge 1,4 miliardi di euro per i prossimi 24 mesi, con "
                        "priorità per modelli multilingua conformi all'AI Act europeo."
                    ),
                ),
                RawNewsItem(
                    outlet_name="Punto Informatico",
                    title="AI aperta in UE: 1,4 miliardi per nuove AI Factories accessibili alle PMI",
                    url="https://www.punto-informatico.it/",
                    category="tech_ai",
                    summary_hint=(
                        "Il programma europeo destina 1,4 miliardi di euro all'espansione delle "
                        "AI Factories con chip di nuova generazione dedicati all'addestramento di "
                        "modelli open-weight conformi all'AI Act. Secondo fonti vicine al dossier, "
                        "anche l'Italia parteciperà con un nodo ad alta capacità."
                    ),
                ),
                RawNewsItem(
                    outlet_name="TechCrunch",
                    title="Europe commits €1.4B to expand public AI Factories for open-weight models",
                    url="https://techcrunch.com/",
                    category="tech_ai",
                    summary_hint=(
                        "European research consortia confirmed a €1.4 billion allocation over 24 months "
                        "to boost compute access for startups building open-weight multilingual AI "
                        "aligned with the EU AI Act. Some industry analysts noted hardware delivery "
                        "timelines could face minor supply bottlenecks."
                    ),
                ),
            ],
        ),
        NewsCluster(
            topic_id="tech-ai-browser-agents-standard",
            category="tech_ai",
            topic_title="Cresce l'adozione degli standard per agenti AI autonomi nel web",
            items=[
                RawNewsItem(
                    outlet_name="Hardware Upgrade",
                    title="Agenti AI e protocolli aperti: cresce lo standard per l'interazione sicura",
                    url="https://www.hwupgrade.it/",
                    category="tech_ai",
                    summary_hint=(
                        "Diversi fornitori cloud e team open source hanno adottato specifiche comuni "
                        "per consentire agli agenti AI di interagire con database e browser in sandbox "
                        "isolate, riducendo i rischi di esecuzione non autorizzata."
                    ),
                ),
                RawNewsItem(
                    outlet_name="The Verge",
                    title="AI browser agents move toward sandboxed permissions and open tool protocols",
                    url="https://www.theverge.com/",
                    category="tech_ai",
                    summary_hint=(
                        "Major developer platforms are converging on open tool protocols and sandboxed "
                        "browser environments for autonomous AI agents. Security researchers stress "
                        "that explicit user approval remains critical for sensitive actions."
                    ),
                ),
            ],
        ),
    ],
    "economia": [
        NewsCluster(
            topic_id="economia-tassi-inflazione-eurozona",
            category="economia",
            topic_title="Eurozona: stabilità dei prezzi e prospettive sui tassi di interesse",
            items=[
                RawNewsItem(
                    outlet_name="ANSA Economia",
                    title="Eurozona: inflazione vicina all'obiettivo, mercati cauti sui prossimi tagli",
                    url="https://www.ansa.it/sito/notizie/economia/",
                    category="economia",
                    summary_hint=(
                        "I dati preliminari sull'inflazione dell'area euro mostrano una dinamica intorno "
                        "al 2,1%, sostenuta dal rallentamento dei costi energetici. Le borse europee "
                        "hanno reagito con movimenti contenuti in attesa delle prossime indicazioni "
                        "di politica monetaria da Francoforte."
                    ),
                ),
                RawNewsItem(
                    outlet_name="Il Sole 24 Ore",
                    title="Prezzi nell'area euro al 2,1%: focus sui servizi e sulle mosse BCE",
                    url="https://www.ilsole24ore.com/",
                    category="economia",
                    summary_hint=(
                        "L'indice dei prezzi al consumo nell'Eurozona si attesta al 2,1% su base annua, "
                        "con il comparto energia in moderazione mentre i servizi restano più rigidi. "
                        "Gli operatori restano divisi tra una pausa tecnica e un taglio di 25 punti base."
                    ),
                ),
                RawNewsItem(
                    outlet_name="CNBC Markets",
                    title="Eurozone inflation hovers near 2.1% as traders weigh next central bank step",
                    url="https://www.cnbc.com/",
                    category="economia",
                    summary_hint=(
                        "Preliminary figures put Eurozone inflation at 2.1%, aided by softer energy "
                        "prices while services inflation stays elevated. European equities traded "
                        "mixed as bond yields stabilized."
                    ),
                ),
            ],
        ),
        NewsCluster(
            topic_id="economia-semiconduttori-supply-chain",
            category="economia",
            topic_title="Semiconduttori e investimenti industriali nella filiera europea",
            items=[
                RawNewsItem(
                    outlet_name="Teleborsa",
                    title="Semiconduttori: nuovi ordini industriali spingono il comparto tech europeo",
                    url="https://www.teleborsa.it/",
                    category="economia",
                    summary_hint=(
                        "Il settore europeo dei semiconduttori registra un incremento degli ordini "
                        "legati ai data center e all'automotive elettrico, con ricadute positive sui "
                        "titoli industriali quotati."
                    ),
                ),
                RawNewsItem(
                    outlet_name="ANSA Economia",
                    title="Filiere hi-tech: aumentano gli investimenti per chip dedicati a data center",
                    url="https://www.ansa.it/sito/notizie/economia/",
                    category="economia",
                    summary_hint=(
                        "Gli investimenti in capacità produttiva per chip dedicati a data center e "
                        "automotive continuano a crescere in Europa, sostenuti da cofinanziamenti "
                        "pubblici e accordi di fornitura a lungo termine."
                    ),
                ),
            ],
        ),
    ],
    "attualita": [
        NewsCluster(
            topic_id="attualita-transizione-reti-energia",
            category="attualita",
            topic_title="Piano nazionale per la resilienza delle reti elettriche e rinnovabili",
            items=[
                RawNewsItem(
                    outlet_name="ANSA Top News",
                    title="Energia: potenziamento delle reti elettriche per integrare nuove rinnovabili",
                    url="https://www.ansa.it/",
                    category="attualita",
                    summary_hint=(
                        "Presentato il programma di ammodernamento delle dorsali elettriche e dei "
                        "sistemi di accumulo per ridurre i colli di bottiglia tra produzione da fonti "
                        "rinnovabili e aree industriali. Il piano prevede cantieri su 1.200 km di linee."
                    ),
                ),
                RawNewsItem(
                    outlet_name="AGI",
                    title="Reti elettriche e accumulo: al via interventi su 1.200 km di infrastrutture",
                    url="https://www.agi.it/",
                    category="attualita",
                    summary_hint=(
                        "Gli operatori di rete hanno confermato interventi su 1.200 chilometri di "
                        "collegamenti ad alta tensione e nuovi impianti di accumulo per stabilizzare "
                        "l'energia prodotta da eolico e fotovoltaico. Alcune associazioni locali "
                        "chiedono verifiche ambientali rapide."
                    ),
                ),
                RawNewsItem(
                    outlet_name="SkyTG24",
                    title="Transizione energetica, investimenti su reti e stoccaggio per evitare sprechi",
                    url="https://tg24.sky.it/",
                    category="attualita",
                    summary_hint=(
                        "Con 1.200 km di linee in aggiornamento e nuove batterie di rete, l'obiettivo "
                        "è integrare più energia rinnovabile riducendo i costi di dispacciamento per "
                        "famiglie e imprese."
                    ),
                ),
            ],
        ),
        NewsCluster(
            topic_id="attualita-mobilita-ferroviaria-alta-velocita",
            category="attualita",
            topic_title="Mobilità sostenibile: nuovi collegamenti ferroviari e digitalizzazione trasporti",
            items=[
                RawNewsItem(
                    outlet_name="AGI",
                    title="Trasporti: estesa la digitalizzazione della segnaletica sulle tratte principali",
                    url="https://www.agi.it/",
                    category="attualita",
                    summary_hint=(
                        "Prosegue l'installazione del sistema europeo di gestione digitale del traffico "
                        "ferroviario ERTMS sulle linee principali, con l'obiettivo di aumentare la "
                        "frequenza dei convogli e la puntualità."
                    ),
                ),
                RawNewsItem(
                    outlet_name="BBC World",
                    title="European rail corridors roll out digital signalling to boost cross-border capacity",
                    url="https://www.bbc.com/news",
                    category="attualita",
                    summary_hint=(
                        "Rail operators across European corridors are accelerating deployment of the "
                        "ERTMS digital signalling standard to improve punctuality and cross-border "
                        "train frequency."
                    ),
                ),
            ],
        ),
    ],
}

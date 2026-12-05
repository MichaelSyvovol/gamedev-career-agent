import json
from pathlib import Path

PRESET = json.loads((Path(__file__).parent.parent / "presets" / "gamedev" / "sources.json").read_text(encoding="utf-8"))
ENTRIES = [e for c in PRESET["sources"] for e in c["entries"]]
URLS = {e["url"] for e in ENTRIES if e["url"]}
NAMES = {e["name"] for e in ENTRIES}
ACCESS = {"api", "public-html", "login", "telegram-public", "facebook-group", "paste"}

GUIDE_URLS = [
    "https://sorcery.gg/", "https://outscal.com/jobs", "https://gamejobs.co", "https://jobs.gamejobs.com/jobs",
    "https://gracklehq.com/jobs", "https://xpgamejobs.com", "https://www.gamesjobsdirect.com/", "https://hitmarker.net/jobs",
    "https://ten.gg/jobs", "https://careers.playventures.vc/jobs", "https://jobs.gamesindustry.biz", "https://remotegamejobs.com",
    "https://www.indeed.com", "https://www.glassdoor.com", "https://www.monster.com", "https://www.dice.com",
    "https://weworkremotely.com", "https://remote.co", "https://www.flexjobs.com", "https://www.idealist.org",
    "https://www.snagajob.com", "https://www.craigslist.org", "https://jobs.smartrecruiters.com/",
    "https://www.ziprecruiter.com", "https://www.careerbuilder.com", "https://www.simplyhired.com",
    "https://www.indeed.com/worldwide", "https://ingamejob.com/en", "https://gamedev.dou.ua/jobs/", "https://djinni.co/jobs/",
    # regional
    "https://gamesjobslive.niceboard.co/", "https://gamesindustryafrica.com/jobs/", "https://gameindustry.be/job/",
    "https://www.careerinsights.net/", "https://thegamesnetwork.net/", "https://gamesjobs.fi/open-positions/",
    "https://neogames.fi/about-the-industry/", "https://emploi.afjv.com", "https://gamesjobsgermany.de",
    "https://www.games-career.com/de", "https://www.gamesmap.de", "https://gamedevelopers.ie/category/jobs-and-internships",
    "https://nzgda.com/jobs", "https://gamejobs.eu/", "http://tsumea.com/jobs", "https://www.skillshot.pl",
    "https://scottishgames.net/companydirectory/",
    "https://www.sdi.co.uk/business-in-scotland/work-in-scotland/career-opportunities/video-games",
    "https://stratos-ad.com/trabajo", "https://sgda.sk/jobs/", "https://www.sgda.ch/jobs/", "https://gamesmap.uk/#/map",
    "https://tiga.org/jobs",
    # telegram, facebook
    "https://t.me/s/gdjobs", "https://t.me/s/gamedevjob", "https://t.me/s/cyprusithr",
    "https://www.facebook.com/groups/481292985350616",
    # reports
    "https://www.konvoy.vc/content/gaming-industry-report-q3-2023", "https://newzoo.com/resources?type=trendreports&tag=all",
    "https://nikopartners.com/reports/", "https://gda.cz/czech-games-industry-study/",
    "https://www.videogameseurope.eu/data-key-facts/", "https://www.playfinland.fi/",
    "http://en.iideassociation.com/reports/industry.kl", "https://www.dutchgamegarden.nl/games-monitor/",
    "https://gic.gd/polish-game-industry", "https://sgda.sk/statistics/", "https://sgda.sk/slovak-game-industry-catalog/",
    "https://dataspelsbranschen.se/game-developer-index",
]


def test_guide_sources_present():
    assert [u for u in GUIDE_URLS if u not in URLS] == []
    assert {"Jobico", "LinkedIn"} <= NAMES


def test_every_entry_has_access_and_login_value():
    assert ENTRIES
    for e in ENTRIES:
        assert e["access"] in ACCESS, e["name"]
        assert isinstance(e["login_value"], bool), e["name"]
        assert e["url"] or "ask the owner for the URL" in e["note"], e["name"]


def test_access_rules():
    by = {e["name"]: e for e in ENTRIES}
    assert by["LinkedIn"]["access"] == "login" and by["Djinni"]["access"] == "api"
    assert by["Telegram @gdjobs"]["access"] == "telegram-public"
    assert any(e["access"] == "facebook-group" for e in ENTRIES)
    assert all(by[n]["login_value"] for n in ("Outscal", "GameDev DOU", "InGameJob", "Hitmarker", "Sorcery", "Grackle HQ", "Work With Indies"))

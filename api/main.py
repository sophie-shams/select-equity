#1. Créer l’application et repérer les dossiers
import csv
import math
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse


app = FastAPI(title="Select Equity")
dossier_api = Path(__file__).resolve().parent
dossier_donnees = dossier_api.parent / "data" / "processed"

#2. Lire les fichiers CSV
def lignes_csv(nom):
    for dossier in (dossier_api, dossier_donnees):
        chemin = dossier / nom
        if chemin.is_file():
            with chemin.open(encoding="utf-8-sig", newline="") as fichier:
                premiere_ligne = fichier.readline()
                fichier.seek(0)
                separateur = ";" if ";" in premiere_ligne else ","
                yield from csv.DictReader(fichier, delimiter=separateur)
            return
    raise HTTPException(status_code=503, detail="Fichier manquant : " + nom)

#3. Retrouver la fiche d’une action
def trouver_action(ticker):
    ticker = ticker.strip().upper()
    for action in lignes_csv("fiche_actions_2025.csv"):
        if action["Ticker"] == ticker:
            return action
    return None

#4. Renvoyer la fiche action via l’API
@app.get("/actions/{ticker}")
def lire_action(ticker: str):
    action = trouver_action(ticker)
    if action is None:
        raise HTTPException(status_code=404, detail="Action introuvable")
    return action

#5. Convertir les valeurs en nombres
def nombre(valeur):
    try:
        resultat = float(str(valeur).strip().replace(",", "."))
    except ValueError:
        return None
    return resultat if math.isfinite(resultat) else None

#6. Préparer les données du graphique face à SOXX
@app.get("/actions/{ticker}/performance", summary="Comparer l’action à SOXX en base 100")
def performance(ticker: str):
    action = lire_action(ticker)
    symbole = action["Ticker"]
    series = {symbole: {}, "SOXX": {}}
    for ligne in lignes_csv("performance_base_100_2021_2025.csv"):
        groupe = series.get(ligne["Ticker"])
        if groupe is not None:
            valeur = nombre(ligne["Indice_base_100"])
            if valeur is not None:
                groupe[ligne["Date"]] = valeur
    dates = sorted(series[symbole].keys() & series["SOXX"].keys())
    if not dates:
        raise HTTPException(status_code=404, detail="Aucune séance commune avec SOXX")
    return [
        {"date": date, "action": series[symbole][date], "soxx": series["SOXX"][date]}
        for date in dates
    ]
#7. Calculer le score et déterminer le signal d’entrée
@app.get("/actions/{ticker}/signal", summary="Lire le statut du modèle et le signal d’entrée")
def signal_action(ticker: str):
    action = lire_action(ticker)
    symbole = action["Ticker"]
    date_analyse = action["Date_analyse"]

    complement = next((ligne for ligne in lignes_csv("indicateurs_complementaires_2025.csv")
                       if ligne["Ticker"] == symbole), {})
    suivi = next((ligne for ligne in lignes_csv("suivi_entree_2025.csv")
                  if ligne["Ticker"] == symbole and ligne["Date"] == date_analyse), {})
    prix = next((ligne for ligne in lignes_csv("prix_seuil_entree_2025.csv")
                 if ligne["Ticker"] == symbole), {})

    ecart = nombre(action.get("Ecart_vs_SOXX_points"))
    perte = nombre(action.get("Perte_maximale_pct"))
    pe = nombre(action.get("PE_historique"))
    dette = nombre(complement.get("Dette_nette_sur_EBITDA"))
    croissance = nombre(complement.get("Croissance_CA_pct"))
    regles = (
        ("Écart de performance face à SOXX", ecart, " pts", "> 0 pt",
         ecart is not None and ecart > 0),
        ("Perte maximale en valeur absolue", abs(perte) if perte is not None else None, " %", "≤ 60 %",
         perte is not None and abs(perte) <= 60),
        ("P/E historique", pe, "", "> 0 et ≤ 50",
         pe is not None and 0 < pe <= 50),
        ("Dette nette / EBITDA", dette, " ×", "≤ 2 ×",
         dette is not None and dette <= 2),
        ("Croissance du chiffre d’affaires", croissance, " %", "≥ 10 %",
         croissance is not None and croissance >= 10),
    )
    criteres = [
        {"libelle": libelle, "valeur": valeur, "unite": unite, "seuil": seuil, "points": int(rempli)}
        for libelle, valeur, unite, seuil, rempli in regles
    ]
    score = sum(critere["points"] for critere in criteres)
    statut = "Achat" if score >= 4 else "Conserver" if score >= 2 else "Ne pas acheter"
    z = nombre(suivi.get("Ecart_relatif_SOXX"))
    entree = "Indisponible"
    if score < 2:
        entree = "Ne pas acheter"
    elif z is not None:
        entree = "Seuil d’entrée atteint" if z <= -1 else "Attendre un repli relatif"
    return {
        "score": score,
        "criteres": criteres,
        "statut": statut,
        "entree": entree,
        "z_score": z,
        "cours_cloture": nombre(suivi.get("Cloture")),
        "prix_entree": nombre(prix.get("Prix_seuil_entree_USD")),
        "prix_sortie": nombre(prix.get("Prix_sortie_estime_USD")),
    }

#8. Construire l’interface et mettre la fiche à jour
@app.get("/interface", response_class=HTMLResponse)
def interface():
    return """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Select Equity · Fiche action</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #1b2041;
      --muted: #565775;
      --line: #e6e5f1;
      --lilac: #d4d4fe;
      --lavender: #a9a8fe;
      --iris: #7d7bfd;
      --accent: #4944aa;
      --courbe-action: #4944aa;
      --courbe-soxx: #b42332;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: #f7f7fc;
      color: var(--ink);
      font: 16px/1.5 system-ui, -apple-system, sans-serif;
    }
    .wrap { max-width: 1120px; margin: auto; padding-inline: clamp(18px, 5vw, 52px); }
    header { background: white; border-bottom: 1px solid var(--line); }
    header .wrap { min-height: 64px; display: flex; align-items: center; gap: 12px; }
    .mark {
      width: 30px; height: 30px; border-radius: 9px;
      background: linear-gradient(135deg, var(--lilac), var(--iris));
      box-shadow: inset 0 0 0 1px #23205115;
    }
    .brand { font-weight: 750; letter-spacing: -.025em; }
    .docs { margin-left: auto; color: var(--accent); font-size: .88rem; text-decoration-thickness: 1px; }
    main.wrap { padding-top: clamp(24px, 5vw, 52px); padding-bottom: 42px; }
    .overview {
      display: flex; justify-content: space-between; align-items: end; gap: 24px;
      background: linear-gradient(115deg, #edecff 12%, var(--lilac) 82%, var(--lavender));
      padding: clamp(22px, 4vw, 40px); border: 1px solid #dcdaf6; border-radius: 22px;
    }
    h1 { margin: 0 0 5px; font-size: clamp(2rem, 5vw, 3.2rem); line-height: 1.06; letter-spacing: -.055em; }
    p { margin: 0; }
    .subtitle { color: #46446d; }
    label { display: block; margin-bottom: 6px; font-size: .86rem; font-weight: 650; }
    select {
      width: 100%; min-width: 184px; padding: 10px 12px;
      border: 1px solid #7772c0; border-radius: 9px; background: white;
      color: var(--ink); font: inherit; font-weight: 600;
    }
    :focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }
    .identity { display: flex; flex-wrap: wrap; align-items: baseline; gap: 7px 12px; margin: 30px 0 4px; }
    .identity h2 { font-size: 1.75rem; letter-spacing: -.035em; margin: 0; }
    .ticker { background: var(--lilac); padding: 2px 9px; border-radius: 6px; font-weight: 750; font-size: .8rem; }
    .isin, .status { color: var(--muted); font-size: .9rem; }
    .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
    .status:not(:empty) { margin-top: 16px; }
    section h3 { margin: 24px 0 10px; font-size: 1.04rem; }
    dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 0; }
    dl > div {
      min-width: 0; padding: 17px 18px; background: white;
      border: 1px solid var(--line); border-top: 3px solid var(--lavender); border-radius: 12px;
    }
    dt { color: var(--muted); font-size: .88rem; font-weight: 620; }
    dd { margin: 5px 0 0; font-size: clamp(1.25rem, 3vw, 1.8rem); font-weight: 750; letter-spacing: -.04em; font-variant-numeric: tabular-nums; }
    .panel { padding: clamp(14px, 3vw, 22px); background: white; border: 1px solid var(--line); border-radius: 12px; }
    [hidden] { display: none !important; }
    .cloture { min-width: 190px; padding: 10px 14px; margin: 0 0 14px; background: #edecff; border: 1px solid #dcdaf6; border-radius: 9px; display: inline-block; }
    .cloture-label { display: block; color: var(--muted); font-size: .86rem; font-weight: 620; }
    .cloture strong { font-size: 1.4rem; font-variant-numeric: tabular-nums; }
    .chart { display: block; width: 100%; height: clamp(230px, 36vw, 360px); }
    .legend { display: flex; flex-wrap: wrap; gap: 8px 24px; font-size: .94rem; font-weight: 650; }
    .legend span::before { content: ""; display: inline-block; width: 18px; border-top: 3px solid var(--courbe-action); margin-right: 7px; vertical-align: middle; }
    .legend span + span::before { border-top: 3px dashed var(--courbe-soxx); }
    .note { margin-top: 9px; color: var(--muted); font-size: .86rem; }
    .criteres { margin-top: 16px; }
    .criteres h4 { margin: 0 0 8px; font-size: 1rem; }
    .criteres table { width: 100%; border-collapse: collapse; font-size: .9rem; }
    .criteres th, .criteres td { padding: 10px 8px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--line); }
    .criteres thead th { color: var(--muted); font-size: .83rem; }
    .criteres tbody th { font-weight: 650; }
    .criteres td:last-child, .criteres thead th:last-child { text-align: right; white-space: nowrap; }
    .point { font-weight: 750; }
    @media (max-width: 430px) {
      .criteres th, .criteres td { padding-inline: 4px; }
    }
    .signal-positive { color: #15583b; }
    .signal-wait { color: #82530a; }
    .signal-negative { color: #9c2c46; }
    footer { border-top: 1px solid var(--line); margin-top: 28px; padding-top: 14px; color: var(--muted); font-size: .83rem; }
    @media (max-width: 640px) {
      .overview { align-items: stretch; flex-direction: column; }
      dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 370px) { dl { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <header>
    <div class="wrap">
      <span class="mark" aria-hidden="true"></span>
      <span class="brand">Select Equity</span>
      <a class="docs" href="/docs">Documentation API</a>
    </div>
  </header>
  <main class="wrap">
    <div class="overview">
      <div>
        <h1>Fiche action</h1>
        <p class="subtitle">Analyse au 31 décembre 2025 · SOXX comme référence</p>
      </div>
      <div>
        <label for="action">Choisir une action</label>
        <select id="action">
          <option value="AMD">AMD</option>
          <option value="AVGO">Broadcom</option>
          <option value="INTC">Intel</option>
          <option value="MRVL">Marvell</option>
          <option value="NVDA">NVIDIA</option>
        </select>
      </div>
    </div>
    <p id="statut" class="status" role="status"></p>
    <div id="fiche" hidden>
      <div class="identity">
        <h2 id="entreprise"></h2>
        <span class="ticker" id="ticker"></span>
        <span class="isin" id="isin"></span>
      </div>
      <section>
        <h3>Performance et risque</h3>
        <dl>
          <div><dt>Rendement cumulé</dt><dd id="rendement"></dd></div>
          <div><dt>Écart face à SOXX</dt><dd id="ecart"></dd></div>
          <div><dt>Perte maximale</dt><dd id="perte"></dd></div>
        </dl>
      </section>
      <section>
        <h3>Comptes et valorisation</h3>
        <dl>
          <div><dt>Dette nette</dt><dd id="dette"></dd></div>
          <div><dt>Marge opérationnelle</dt><dd id="marge"></dd></div>
          <div><dt>P/E historique</dt><dd id="pe"></dd></div>
        </dl>
      </section>
      <section>
        <h3>Statut du modèle et signal d’entrée</h3>
        <p id="signal-message" class="note" role="status"></p>
        <div id="signal" hidden>
          <dl>
            <div><dt>Score Select Equity</dt><dd id="score"></dd></div>
            <div><dt>Statut du modèle</dt><dd id="modele"></dd></div>
            <div><dt>Signal d’entrée</dt><dd id="entree"></dd></div>
            <div><dt>Z-score face à SOXX</dt><dd id="z-score"></dd></div>
            <div><dt>Prix maximum d’entrée estimé</dt><dd id="prix-entree"></dd></div>
            <div><dt>Prix de sortie estimé</dt><dd id="prix-sortie"></dd></div>
          </dl>
          <div class="panel criteres">
            <h4 id="titre-criteres">Les cinq critères du score</h4>
            <table aria-labelledby="titre-criteres">
              <thead>
                <tr>
                  <th scope="col">Critère</th>
                  <th scope="col">Valeur</th>
                  <th scope="col">Seuil</th>
                  <th scope="col">Point</th>
                </tr>
              </thead>
              <tbody id="ligne-criteres"></tbody>
            </table>
            <p class="note">Le score additionne les points des cinq critères. Une valeur indisponible compte pour zéro point.</p>
          </div>
          <p class="note">Le seuil d’entrée est atteint si le score est d’au moins 2/5 et si le z-score est inférieur ou égal à −1. Prix estimés à SOXX constant.</p>
        </div>
      </section>
      <section>
        <h3>Performance comparée en base 100</h3>
        <div class="panel">
          <p class="cloture">
            <span class="cloture-label">Cours de clôture au 31/12/2025</span>
            <strong id="cours-cloture">Chargement…</strong>
          </p>
          <div class="legend" id="legende" hidden>
            <span id="legende-action"></span><span id="legende-soxx"></span>
          </div>
          <canvas class="chart" id="graphique" role="img" aria-label="Évolution comparée de l’action et de SOXX" hidden></canvas>
          <p id="graph-message" class="note" role="status"></p>
        </div>
      </section>
      <footer>Cours historiques de Yahoo Finance · Comptes de SEC EDGAR</footer>
    </div>
  </main>
  <script>
    const menu = document.getElementById("action");
    const fiche = document.getElementById("fiche");
    const statut = document.getElementById("statut");
    const format = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2, useGrouping: true });
    const signalPanel = document.getElementById("signal");
    const graphique = document.getElementById("graphique");
    const legende = document.getElementById("legende");
    const graphMessage = document.getElementById("graph-message");
    const signalMessage = document.getElementById("signal-message");
    const formatCours = new Intl.NumberFormat("fr-FR", {
      minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: true
    });
    let requete = null;
    let historique = [];

    function separerMilliers(texte) {
      return Array.from(texte).map(caractere => {
        const code = caractere.charCodeAt(0);
        return code === 160 || code === 8239 ? String.fromCharCode(32) : caractere;
      }).join("");
    }

    async function lireJSON(url, signal) {
      const reponse = await fetch(url, { signal });
      if (!reponse.ok) {
        const erreur = await reponse.json();
        throw new Error(erreur.detail || "Données indisponibles");
      }
      return reponse.json();
    }

    function tracer() {
      if (graphique.hidden || fiche.hidden || historique.length === 0) return;
      const largeur = graphique.clientWidth;
      const hauteur = graphique.clientHeight;
      const echelle = window.devicePixelRatio || 1;
      graphique.width = Math.round(largeur * echelle);
      graphique.height = Math.round(hauteur * echelle);
      const ctx = graphique.getContext("2d");
      ctx.scale(echelle, echelle);
      const gauche = 50;
      const droite = largeur - 14;
      const haut = 20;
      const bas = hauteur - 28;
      const dates = historique.map(point => Date.parse(point.date));
      const debut = dates[0];
      const fin = dates[dates.length - 1];
      const valeurs = historique.flatMap(point => [point.action, point.soxx]);
      const minimum = 0;
      const pic = Math.max(...valeurs);
      const cible = pic / 5;
      const pas = [25, 50, 75, 100, 150, 200, 250, 300, 500, 750, 1000]
        .find(intervalle => intervalle >= cible) || Math.ceil(cible / 1000) * 1000;
      const maximum = Math.max(pas, Math.ceil(pic * 1.04 / pas) * pas);
      const x = t => gauche + (t - debut) / (fin - debut || 1) * (droite - gauche);
      const y = v => bas - (v - minimum) / maximum * (bas - haut);

      ctx.font = "13px system-ui";
      ctx.fillStyle = "#565775";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (let niveau = minimum; niveau <= maximum; niveau += pas) {
        ctx.strokeStyle = "#e1e0ee";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(gauche, y(niveau));
        ctx.lineTo(droite, y(niveau));
        ctx.stroke();
        ctx.fillText(format.format(niveau), gauche - 7, y(niveau));
      }
      ctx.textAlign = "center";
      const premierAn = new Date(debut).getUTCFullYear();
      const dernierAn = new Date(fin).getUTCFullYear();
      for (let an = premierAn + 1; an <= dernierAn; an++) {
        const position = x(Date.UTC(an, 0, 1));
        if (position >= gauche && position <= droite) ctx.fillText(String(an), position + 5, bas + 16);
      }
      function courbe(cle, couleur, tirets) {
        ctx.strokeStyle = couleur;
        ctx.setLineDash(tirets);
        ctx.lineWidth = 2.8;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.beginPath();
        historique.forEach((point, index) => {
          if (index === 0) ctx.moveTo(x(dates[index]), y(point[cle]));
          else ctx.lineTo(x(dates[index]), y(point[cle]));
        });
        ctx.stroke();
      }
      const couleurs = getComputedStyle(graphique);
      courbe("action", couleurs.getPropertyValue("--courbe-action").trim(), []);
      courbe("soxx", couleurs.getPropertyValue("--courbe-soxx").trim(), [7, 5]);
    }

    function afficherCriteres(criteres) {
      const tableau = document.getElementById("ligne-criteres");
      tableau.textContent = "";
      for (const critere of criteres) {
        const ligne = tableau.insertRow();
        const libelle = document.createElement("th");
        libelle.scope = "row";
        libelle.textContent = critere.libelle;
        ligne.appendChild(libelle);
        const valeur = ligne.insertCell();
        valeur.textContent = critere.valeur === null
          ? "Indisponible"
          : separerMilliers(format.format(critere.valeur)) + critere.unite;
        ligne.insertCell().textContent = critere.seuil;
        const point = ligne.insertCell();
        point.textContent = critere.points + " / 1";
        point.className = critere.points ? "point signal-positive" : "point signal-negative";
      }
    }

    function afficherSignal(donnees) {
      afficherCriteres(donnees.criteres);
      afficherValeur("score", donnees.score, " / 5");
      const modele = document.getElementById("modele");
      modele.textContent = donnees.statut;
      modele.className = donnees.statut === "Achat" ? "signal-positive"
        : donnees.statut === "Conserver" ? "signal-wait" : "signal-negative";
      const entree = document.getElementById("entree");
      entree.textContent = donnees.entree;
      entree.className = donnees.entree === "Seuil d’entrée atteint" ? "signal-positive"
        : donnees.entree === "Ne pas acheter" ? "signal-negative" : "signal-wait";
      afficherValeur("z-score", donnees.z_score, "");
      afficherValeur("cours-cloture", donnees.cours_cloture, " USD", formatCours);
      afficherValeur("prix-entree", donnees.prix_entree, " USD");
      afficherValeur("prix-sortie", donnees.prix_sortie, " USD");
      signalPanel.hidden = false;
      signalMessage.textContent = "";
    }

    function afficherGraphique(points, nom) {
      historique = points;
      const dernier = points[points.length - 1];
      document.getElementById("legende-action").textContent = nom;
      document.getElementById("legende-soxx").textContent = "SOXX";
      graphMessage.textContent = "Les deux séries partent de 100 au 31 décembre 2020.";
      graphique.setAttribute("aria-label", nom + " et SOXX en base 100. Valeurs finales : "
        + format.format(dernier.action) + " et " + format.format(dernier.soxx) + ".");
      legende.hidden = false;
      graphique.hidden = false;
      tracer();
    }

    function chargerDetails(url, signal, message, afficher, signalerErreur = () => {}) {
      lireJSON(url, signal).then(donnees => {
        if (!signal.aborted) afficher(donnees);
      }).catch(erreur => {
        if (!signal.aborted) {
          message.textContent = erreur.message;
          signalerErreur();
        }
      });
    }

    function afficherValeur(id, valeur, unite, formatNombre = format) {
      const valide = valeur != null && String(valeur).trim() !== "" && Number.isFinite(Number(valeur));
      document.getElementById(id).textContent = valide ? separerMilliers(formatNombre.format(Number(valeur))) + unite : "Indisponible";
    }

    async function afficherFiche() {
      if (requete) requete.abort();
      requete = new AbortController();
      const signal = requete.signal;
      const nom = menu.options[menu.selectedIndex].text;
      fiche.hidden = true;
      signalPanel.hidden = true;
      graphique.hidden = true;
      legende.hidden = true;
      document.getElementById("cours-cloture").textContent = "Chargement…";
      signalMessage.textContent = "Chargement…";
      graphMessage.textContent = "Chargement…";
      statut.classList.remove("sr-only");
      statut.textContent = "Chargement de la fiche de " + nom + "…";

      try {
        const reponse = await fetch("/actions/" + encodeURIComponent(menu.value), { signal });
        if (!reponse.ok) throw new Error();
        const action = await reponse.json();
        if (signal.aborted) return;

        document.getElementById("entreprise").textContent = nom;
        document.getElementById("ticker").textContent = action.Ticker;
        document.getElementById("isin").textContent = action.ISIN ? "ISIN " + action.ISIN : "";
        afficherValeur("rendement", action.Rendement_cumule_pct, " %");
        afficherValeur("ecart", action.Ecart_vs_SOXX_points, " pts");
        afficherValeur("perte", action.Perte_maximale_pct, " %");
        afficherValeur("dette", action.Dette_nette_MUSD, " M USD");
        afficherValeur("marge", action.Marge_operationnelle_pct, " %");
        afficherValeur("pe", action.PE_historique, "");
        fiche.hidden = false;
        statut.textContent = "Fiche de " + nom + " affichée.";
        statut.classList.add("sr-only");
        const url = "/actions/" + encodeURIComponent(action.Ticker);
        chargerDetails(url + "/signal", signal, signalMessage, afficherSignal, () => {
          document.getElementById("cours-cloture").textContent = "Indisponible";
        });
        chargerDetails(url + "/performance", signal, graphMessage, points => afficherGraphique(points, nom));
      } catch (erreur) {
        if (signal.aborted) return;
        statut.textContent = "Impossible de charger la fiche de " + nom + ".";
      }
    }

    window.addEventListener("resize", tracer);
    menu.addEventListener("change", afficherFiche);
    afficherFiche();
  </script>
</body>
</html>
"""

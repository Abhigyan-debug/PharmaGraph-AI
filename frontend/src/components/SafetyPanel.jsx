function SafetyPanel() {
  return (
    <article className="sheet reading" aria-labelledby="limits-heading">
      <h1 id="limits-heading">Limitations</h1>
      <p className="lead">
        PharmGraph AI is a student decision-support prototype. It does not replace a doctor or
        pharmacist, and nothing here is medical advice.
      </p>

      <h2>No record is not “safe”</h2>
      <p>
        Interactions come from the TDC DrugBank DDI set: 191,402 pairs over 1,706 drugs. A pair that
        is missing from it may still interact, and a drug that isn’t in it can’t be checked.
      </p>

      <h2>Severity is partial</h2>
      <p>
        About 45% of documented pairs (85,756) have a severity from DDInter 2.0, KEGG or the Ayvaz et
        al. merged set. The rest show “Severity not reported”; we never guess a level. When sources
        disagree, the most severe level is shown and every source’s own label is listed under the
        result.
      </p>

      <h2>“Contraindicated” comes only from a source</h2>
      <p>
        A pair is marked contraindicated only when a source labels it that way (for example FrenchDB
        or KEGG “CI”). A major interaction is not automatically a contraindication.
      </p>

      <h2>What your account stores</h2>
      <p>
        Your email, your password as a scrypt hash (never the password itself), your sign-in sessions, and for
        each check the drugs you chose and when. Nothing else about you or your health. Only you can see your
        checks. Delete any of them, or your whole account with everything in it, from the History page.
      </p>

      <h2>Prescription photos</h2>
      <p>
        A photo you choose is read inside your browser and never uploaded. Only the words read from it are sent,
        to look up drug names, and they are not stored. The reader handles printed text best and often misreads
        handwriting, and it only knows the names in our list, which come from US sources: many Indian brands
        (Crocin, Dolo, Ecosprin) are not in it, and a close-looking name may be suggested instead, with the
        name it matched shown beside it. Check every drug before adding it.
      </p>

      <h2>What a drug is for, and the AI summaries</h2>
      <p>
        Drug classes come from MeSH and the conditions a drug may treat from MED-RT, both from the U.S. National
        Library of Medicine. They describe general, US use, not what your doctor intends for you. The short “AI
        summary” on some drugs was written once, ahead of time, by Google’s Gemini model, told to reword only those
        facts in plain English and to add nothing. It was not checked by a doctor and can still be wrong; where it
        and the listed facts disagree, trust the facts. Nothing you enter is sent to an AI model.
      </p>

      <h2>Data sources</h2>
      <p>
        This product uses publicly available data from the U.S. National Library of Medicine (NLM), National
        Institutes of Health, Department of Health and Human Services; NLM is not responsible for the product and does
        not endorse or recommend this or any other product.
      </p>

      <h2>Predictions are unconfirmed</h2>
      <p>
        The graph neural network scores pairs that have no record, from the pattern of documented interactions
        around each drug. Its results are shown in their own section, carry no severity, and have not been
        checked by anyone. A prediction is a question to ask a pharmacist, not an answer.
      </p>

      <h2>How good the model is, and where it is weak</h2>
      <ul>
        <li>
          On held-out pairs it ranks real interactions above non-interactions well (test AUPR 0.974). That test
          used as many non-interacting pairs as interacting ones, picked at random, which is easier than real
          life, so real accuracy is lower.
        </li>
        <li>
          It learns only from documented interactions, not from chemistry. A drug with few documented partners
          gives it almost nothing to go on, so drugs with fewer than 5 are not scored at all. On drugs with
          few partners its test score was far lower (AUPR 0.09).
        </li>
        <li>
          Every drug it scores was in its training data. It can’t say anything about a drug that isn’t in our
          list.
        </li>
        <li>
          A score under 0.50 means the model sees no pattern. That is not evidence that a combination is safe.
        </li>
        <li>
          The confidence bands (low, medium, high) come from that same balanced test, where about 98 in 100
          “high” pairs and 89 in 100 of all pairs above 0.50 were real interactions.
        </li>
      </ul>
    </article>
  );
}

export default SafetyPanel;

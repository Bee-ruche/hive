/-! The statements' gate of the proof kind (docs/proof-judge.md, section 6), the hive's own program: `proof.py
--statements-gate` compiles the project's statements (`Statements`) and its witnesses (`Witnesses`, where the project
holds them), then runs this file with one line per statement of the manifest, `#eval beeGate "<name>" …`, appended. Each
prints one line, `BEE-GATE <name> <OK|NOTE|WRONG> <what>`, read by proof.py. It changes nothing: it reads the
environment the two modules built. (The import of `Witnesses`, where the project holds them, is put before this text.) -/
open Lean Meta Elab Command

/-- The axioms a statement's type, or a witness, may rest on: the system's standard three. -/
def beeStandard : Array Name := #[``propext, ``Classical.choice, ``Quot.sound]

/-- The axioms the constants of `e` rest on (each constant's type and body, as `collectAxioms` walks them). -/
def beeAxiomsOf (e : Expr) : MetaM (Array Name) := do
  let mut found : Array Name := #[]
  for c in e.getUsedConstants do
    for a in (← collectAxioms c) do
      unless found.contains a do found := found.push a
  return found

/-- The type a witness of a statement of type `type` must have, derived from it alone: its binders up to its last
hypothesis, each data binder (and each hypothesis a later binder names) made `∃`, each other hypothesis `∧`, in their
order. A hypothesis is a binder whose type is a proposition and whose name is the author's own, as `(h : P)` writes
one, or an instance binder whose type is a proposition, named or not (`[Fact p]`); a premise written in the conclusion
(`P → Q`, `∀ x ∈ s, …`) gets a name of Lean's making, and stays the conclusion's (docs/proof-judge.md, section 6, says
what the gate does not catch). none: the statement has no hypothesis. -/
def beeWitnessType (type : Expr) : MetaM (Option Expr) :=
  forallTelescope type fun xs _ => do
    let mut hyp : Array Bool := #[]
    for x in xs do
      let d ← x.fvarId!.getDecl
      hyp := hyp.push ((← isProp d.type) && (d.binderInfo.isInstImplicit || (!d.userName.hasMacroScopes && !d.userName.isAnonymous)))
    let some k := (List.range xs.size).reverse.find? (fun i => hyp[i]!) | return none
    let mut body ← inferType xs[k]!
    for i in (List.range k).reverse do
      let x := xs[i]!
      if (← isProp (← inferType x)) && !body.containsFVar x.fvarId! then
        body ← mkAppM ``And #[← inferType x, body]
      else
        body ← mkAppM ``Exists #[← mkLambdaFVars #[x] body]
    return some body

def beeSay (name word what : String) : IO Unit :=
  IO.println s!"BEE-GATE {name} {word} {what}"

/-- The gate for one statement, `statement`, and its witness's name, `witness`:
- a theorem of the module, whose type is a proposition resting on the standard axioms alone (no definition built on
  `sorry` or on an axiom), and whose body is left open (it rests on `sorryAx`): WRONG otherwise;
- with hypotheses, a witness: a theorem whose type is the one `beeWitnessType` derives (up to definitional equality: a
  proof of the one is a proof of the other), with the same universe parameters, resting on the standard axioms alone.
  WRONG where it is there and not so; NOTE where there is none (its hypotheses are not shown satisfiable). -/
def beeGate (name : String) (statement witness : Name) : CommandElabM Unit := liftTermElabM do
  let env ← getEnv
  let some (.thmInfo info) := env.find? statement
    | beeSay name "WRONG" "it is not a theorem of the module Statements"
  unless ← isProp info.type do
    beeSay name "WRONG" "its type is not a proposition"
    return
  let bad := (← beeAxiomsOf info.type).filter (fun a => !beeStandard.contains a)
  unless bad.isEmpty do
    beeSay name "WRONG" s!"its type rests on {bad.toList}: a definition built on sorry or on an axiom"
    return
  unless (← collectAxioms statement).contains ``sorryAx do
    beeSay name "WRONG" "its body is not left open (sorry): a task for it would be done already"
    return
  match ← beeWitnessType info.type with
  | none => beeSay name "OK" "no hypothesis: no witness needed"
  | some want =>
    match env.find? witness with
    | none => beeSay name "NOTE" "its hypotheses are not shown satisfiable: no witness"
    | some (.thmInfo w) =>
      if w.levelParams != info.levelParams then
        beeSay name "WRONG" "its witness has other universe parameters than the statement"
      else if !(← isDefEq w.type want) then
        beeSay name "WRONG" s!"its witness does not have the type its hypotheses give: {← ppExpr want}"
      else
        let bad := (← collectAxioms witness).filter (fun a => !beeStandard.contains a)
        if bad.isEmpty then
          beeSay name "OK" "its hypotheses are shown satisfiable by its witness"
        else
          beeSay name "WRONG" s!"its witness rests on {bad.toList}"
    | some _ => beeSay name "WRONG" "its witness is not a theorem"

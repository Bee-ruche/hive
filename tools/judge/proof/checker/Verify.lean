/-
The proof judge's second step (docs/proof-judge.md, sections 1 and 2), in a process of its own: the verdict.

It never imports the candidate's module, whose compiled file the first step wrote from the candidate's own code, and
whose precomputed data (an axioms' list among it) a subverted first step could forge. It imports the project's modules
alone, reads the candidate's constants from that compiled file as data, and has the kernel check each of them again in
that environment (Environment.replay), so that what it then reads is what the kernel accepted, in this process. Then:
- the statement is a theorem of the project's, found by its full name;
- the solution, named `<statement>.solution`, is exactly one theorem among the candidate's constants, not unsafe;
- its type is the statement's type, term for term up to binder names and metadata, the universe parameters as many;
- the axioms it rests on, walked through the candidate's own bodies, are among propext, Classical.choice, Quot.sound;
- none of the candidate's constants is an axiom; an unsafe one, the compiler's alone, is left out, and the kernel
  refuses any safe constant that would use it.

  bee_verify <candidate.olean> <statement name> <import>...

Exit 0 with `ACCEPTED`; exit 1 with `REFUSED <reason>`; exit 2 with `JUDGE-FAILED <reason>`: the judge's own failure.
-/
import Lean
open Lean

def standardAxioms : List Name := [``propext, ``Classical.choice, ``Quot.sound]

/-- Constants that make the kernel run compiled code, or stand for a proof never given. -/
def kernelRuns : List Name := [`Lean.reduceBool, `Lean.reduceNat, `Lean.ofReduceBool, `Lean.ofReduceNat,
  `Lean.trustCompiler, ``sorryAx]  -- (the first five, gone from Lean 4.36, are kept against an older or newer library)

/-- A name as the judge prints it: quoted, every character outside printable ASCII escaped, so that a name cannot
write a line of its own. -/
def shown (n : Name) : String :=
  let escape (c : Char) : String :=
    if c == '"' || c == '\\' then "\\" ++ c.toString
    else if ' ' ≤ c && c ≤ '~' then c.toString
    else "\\u{" ++ String.ofList (Nat.toDigits 16 c.toNat) ++ "}"
  "\"" ++ String.join (n.toString.toList.map escape) ++ "\""

/-- The expression with every metadata node removed, everywhere in it. -/
partial def stripped (e : Expr) : Expr :=
  e.replace fun e => if let .mdata _ inner := e then some (stripped inner) else none

/-- The annotation of every binder of an expression (explicit, implicit, instance…), in order: `Expr.eqv` ignores
them, and an argument made implicit, or an instance's, is another statement. -/
partial def binderInfos (e : Expr) : Array BinderInfo :=
  match e with
  | .forallE _ t b bi | .lam _ t b bi => #[bi] ++ binderInfos t ++ binderInfos b
  | .letE _ t v b _ => binderInfos t ++ binderInfos v ++ binderInfos b
  | .app f a => binderInfos f ++ binderInfos a
  | .mdata _ e | .proj _ _ e => binderInfos e
  | _ => #[]

instance : MonadEnv (ReaderT Environment Id) where
  getEnv := read
  modifyEnv _ := pure ()

/-- A message on one line: a line break in it (a name, an error quoting the candidate) cannot write a line of its own. -/
def oneLine (s : String) : String := s.map fun c => if c == '\n' || c == '\r' then ' ' else c

def refuse (why : String) : IO UInt32 := do
  IO.println s!"REFUSED {oneLine why}"
  return 1

def verify (olean : String) (statement : Name) (imports : List String) : IO UInt32 := do
  let base ← importModules (imports.toArray.map fun m => { module := m.toName }) {} (loadExts := true)
  let (data, _) ← readModuleData olean
  let mut fresh : Std.HashMap Name ConstantInfo := {}
  for c in data.constants do
    if base.contains c.name then return ← refuse s!"the candidate declares {shown c.name}, a name the project's modules hold"
    -- An unsafe constant is the compiler's alone (deriving and inductive types make such helpers): it is left out, and
    -- the kernel refuses any safe constant that would use it.
    if c.isUnsafe then continue
    if let .axiomInfo _ := c then return ← refuse s!"the candidate declares an axiom, {shown c.name}"
    -- Before the kernel sees them: a constant that names one of these would make it run compiled code while it checks.
    let used := c.type.getUsedConstants ++ (c.value?.map Expr.getUsedConstants |>.getD #[])
    if let some bad := used.find? (fun n => kernelRuns.contains n) then
      return ← refuse s!"the candidate's constant {shown c.name} uses {bad}, which makes the kernel run compiled code"
    fresh := fresh.insert c.name c
  let env ← try (pure (Environment.ofKernelEnv (← base.toKernelEnv.replay fresh))) catch e => return ← refuse s!"the kernel refused the candidate's constants: {e}"
  let some stmt := base.find? statement | return ← refuse s!"the project holds no statement {statement}"
  let .thmInfo st := stmt | return ← refuse s!"{statement} is not a theorem of the project's"
  let solution := statement ++ `solution
  let some sol := fresh[solution]? | return ← refuse s!"the candidate holds no theorem {solution}"
  let .thmInfo _ := sol | return ← refuse s!"{solution} is not a theorem"
  let some checked := env.find? solution | return ← refuse s!"{solution} is not in the checked environment"
  let .thmInfo so := checked | return ← refuse s!"{solution} is not a theorem in the checked environment"
  if so.levelParams.length != st.levelParams.length then
    return ← refuse s!"{solution} has {so.levelParams.length} universe parameters, the statement {st.levelParams.length}"
  let soType := (stripped so.type).instantiateLevelParams so.levelParams (st.levelParams.map Level.param)
  unless soType.eqv (stripped st.type) && binderInfos soType == binderInfos (stripped st.type) do
    return ← refuse s!"the type of {solution} is not the statement's type"
  let axioms := Id.run ((collectAxioms (m := ReaderT Environment Id) solution).run env)
  for ax in axioms do
    unless standardAxioms.contains ax do
      return ← refuse s!"{solution} rests on the axiom {ax}"
  IO.println s!"ACCEPTED {solution}"
  return 0

unsafe def main (args : List String) : IO UInt32 := do
  enableInitializersExecution
  try
    match args with
    | olean :: statement :: imports =>
      initSearchPath (← findSysroot)
      verify olean statement.toName imports
    | _ =>
      IO.eprintln "usage: bee_verify <candidate.olean> <statement> <import>..."
      return 2
  catch e =>
    IO.println s!"JUDGE-FAILED {oneLine (toString e)}"
    return 2

/-
The proof judge's first step (docs/proof-judge.md, sections 1 and 3): one candidate file compiled command by command,
each command's syntax read before it is elaborated, against a whitelist of the kinds of syntax a proof file may hold.
A kind outside the list, a name the list bans, an import of a module not allowed, `prelude`, or any error ends the
compilation: the candidate is refused. Otherwise the candidate's module is written as a compiled file, which the second
step (Verify.lean), in a process of its own, checks again with the kernel, compares with the published statement and
audits for axioms. This step decides only what it may refuse; the verdict is the second step's.

  lean --run Compile.lean <allowed-kinds file> <candidate.lean> <module name> <out.olean> <allowed import>...
  lean --run Compile.lean --kinds <file.lean>      (prints the kinds of syntax of a file: for writing the list)

Exit 0: compiled, and written. Exit 1: refused, with one line `REFUSED <reason>`. Exit 2: the judge's own failure.
-/
import Lean
open Lean Elab Frontend Parser

/-- Every kind of syntax node in a syntax tree, and every identifier's name. -/
partial def kindsOf (stx : Syntax) (acc : Array Name) : Array Name :=
  match stx with
  | .node _ k args => args.foldl (fun acc a => kindsOf a acc) (acc.push k)
  | .ident _ _ n _ => acc.push (`ident ++ n)
  | _ => acc

/-- Names whose use runs code, reaches the system, skips a check or makes the kernel run compiled code, whatever kind
of syntax holds them. Some are refused wherever they appear in a name (`unsafeBaseIO`, `ofReduceBool`); others only
as a whole part of it (`IO.FS.writeFile`, but not a lemma whose name happens to hold the letters « IO »); the
elaborator's own namespaces as a prefix (`Lean.Elab…`). -/
def bannedName (n : Name) : Bool :=
  let s := n.toString
  let parts := s.splitOn "."
  ["reduceBool", "reduceNat", "ofReduceBool", "ofReduceNat", "trustCompiler", "native_decide", "sorryAx",
   "implemented_by", "skipKernelTC", "unsafe", "evalExpr", "ptrAddr", "addDecl"].any (fun bad => (s.splitOn bad).length > 1)
  || ["IO", "BaseIO", "EIO", "EStateM", "RealWorld", "System", "Task", "FS", "Process", "Macro", "debug"].any parts.contains
  || ["Lean.Elab", "Lean.Meta", "Lean.Environment", "Lean.Compiler", "Lean.Parser", "Lean.Syntax", "Lean.Kernel",
      "Lean.Core", "Lean.Server"].any (fun bad => s.startsWith bad || s.startsWith ("_root_." ++ bad))

/-- The attributes a candidate may write, by name (`Lean.Parser.Attr.simple` holds any name: this list decides). -/
def allowedAttributes : List String := ["simp", "ext", "reducible", "instance", "local", "scoped"]

/-- The classes a `deriving` clause may name: their handlers are Lean's own code. -/
def allowedDeriving : List String := ["DecidableEq", "Inhabited", "Nonempty", "Ord", "Repr", "BEq", "Hashable", "Fintype"]

/-- The options `set_option` may set, each with its ceiling; 0 means « no limit » for both, and is refused. -/
def allowedOptions : List (String × Nat) := [("maxHeartbeats", 1000000), ("maxRecDepth", 10000)]

/-- Every identifier's name under a node, in order. -/
partial def namesIn (stx : Syntax) : Array Name :=
  match stx with
  | .node _ _ args => args.foldl (fun acc a => acc ++ namesIn a) #[]
  | .ident _ _ n _ => #[n]
  | _ => #[]

/-- The kinds of node that hold names a rule of their own decides, and that rule. -/
def ruleFor (k : Name) (args : Array Syntax) : Option String :=
  let node := Syntax.node .none k args
  if k == `Lean.Parser.Attr.simple then
    match namesIn node |>.toList with
    | n :: _ => if allowedAttributes.contains n.toString then none else some s!"the attribute {n}"
    | [] => some "an attribute with no name"
  else if k == `Lean.Parser.Command.optDeriving then
    (namesIn node).findSome? fun n => if allowedDeriving.contains n.toString then none else some s!"deriving {n}"
  else if k == `Lean.Parser.Command.set_option then
    match args.toList with
    | _ :: opt :: _ :: val :: _ =>
      match opt.getId.toString, val.isNatLit? with
      | name, some v =>
        match allowedOptions.find? (·.1 == name) with
        | some (_, most) => if 0 < v && v ≤ most then none else some s!"set_option {name} {v} (from 1 to {most})"
        | none => some s!"set_option {name}"
      | name, none => some s!"set_option {name} with no whole number"
    | _ => some "a set_option that does not read"
  else if k == `Lean.Parser.Command.open && (namesIn node).isEmpty then some "an open with no name"
  else if k == `Lean.Parser.Module.import then
    args.findSome? fun a => match a with
      | .atom _ v => if ["all", "public", "meta", "private"].contains v.trimAscii.toString then some s!"an import marked {v}" else none
      | .node _ _ inner => inner.findSome? fun b => match b with
        | .atom _ v => if ["all", "public", "meta", "private"].contains v.trimAscii.toString then some s!"an import marked {v}" else none
        | _ => none
      | _ => none
  else if k == `Lean.Parser.Command.sectionHeader then
    -- A section's header may say `noncomputable` and nothing else: `meta` and `public` change how what the section
    -- declares is compiled or exported, and attributes (`@[expose]`) what it exports.
    let word (b : Syntax) : Option String := match b with
      | .atom _ v => if v.trimAscii.toString == "noncomputable" then none else some s!"a section marked {v}"
      | _ => none
    args.findSome? fun a => match a with
      | .node _ inner_k inner => if inner_k == nullKind then inner.findSome? word else none
      | _ => word a
  else none

/-- The first thing in a command the whitelist refuses: a kind of node not listed (every notation of the imported
libraries, `«term…»`, aside), a name a rule refuses, or a banned name. -/
partial def refusedIn (allowed : NameSet) (stx : Syntax) : Option String :=
  match stx with
  | .node _ k args =>
    let isNotation := k.toString.startsWith "«term"
    if k == nullKind || k == groupKind || allowed.contains k || isNotation then
      (ruleFor k args).orElse fun _ => args.findSome? (refusedIn allowed)
    else some s!"syntax of the kind {k}"
  | .ident _ _ n _ => if bannedName n || n.toString == "native" then some s!"the name {n}" else none
  | .atom _ v => if ["native", "+native", "native_decide"].contains v.trimAscii.toString then some s!"the word {v}" else none
  | .missing => some "a missing piece of syntax (a parse error)"

/-- A message on one line: a line break in it (a name, an error quoting the candidate) cannot write a line of its own. -/
def oneLine (s : String) : String := s.map fun c => if c == '\n' || c == '\r' then ' ' else c

def refuse (why : String) : IO UInt32 := do
  IO.println s!"REFUSED {oneLine why}"
  return 1

def errorsIn (log : MessageLog) : IO (Option String) := do
  for m in log.toList do
    if m.severity == .error then
      return some (← m.data.toString).trimAscii.toString
  return none

def compile (kindsFile candidate moduleName out : String) (imports : List String) : IO UInt32 := do
  let allowed : NameSet := ((← IO.FS.readFile kindsFile).splitOn "\n").foldl (fun s l =>
    let l := l.trimAscii.toString
    if l.isEmpty || l.startsWith "#" then s else s.insert l.toName) {}
  let input ← IO.FS.readFile candidate
  let inputCtx := mkInputContext input candidate
  let (header, parserState, messages) ← parseHeader inputCtx
  if let some why := refusedIn allowed header then return ← refuse s!"in the header: {why}"
  let headerImports := headerToImports header
  for i in headerImports do
    unless i.module == `Init || imports.contains i.module.toString do
      return ← refuse s!"the import of {i.module}, a module the project does not allow"
  initSearchPath (← findSysroot)
  let (env, messages) ← processHeader header {} messages inputCtx (trustLevel := 0)
  if let some e ← errorsIn messages then return ← refuse s!"the header: {e}"
  let env := env.setMainModule moduleName.toName
  let mut commandState := Command.mkState env messages {}
  let mut ps := parserState
  repeat
    let scope := commandState.scopes.head!
    let pmctx : ParserModuleContext := { env := commandState.env, options := scope.opts,
                                         currNamespace := scope.currNamespace, openDecls := scope.openDecls }
    let (cmd, ps', messages') := parseCommand inputCtx pmctx ps commandState.messages
    ps := ps'
    -- A parse error refuses the candidate: Lean's parser skips what it cannot read and goes on, and an error it
    -- logs with no node of its own (`.missing`) would otherwise be lost once the command is elaborated.
    if let some e ← errorsIn messages' then return ← refuse s!"a parse error: {e}"
    commandState := { commandState with messages := messages' }
    if cmd.isOfKind ``Lean.Parser.Command.eoi then break
    if isTerminalCommand cmd then return ← refuse "a command that ends the file early (#exit)"
    if let some why := refusedIn allowed cmd then return ← refuse why
    let cmdCtx : Command.Context := { cmdPos := ps.pos, fileName := candidate, fileMap := inputCtx.fileMap,
                                       snap? := none, cancelTk? := none }
    match ← (Command.elabCommandTopLevel cmd cmdCtx).run commandState |>.toIO' with
    | .error e => return ← refuse s!"elaboration: {← e.toMessageData.toString}"
    | .ok ((), s) => commandState := s
    if let some e ← errorsIn commandState.messages then return ← refuse s!"an error: {e}"
  writeModule commandState.env out
  IO.println s!"COMPILED {moduleName}"
  return 0

unsafe def main (args : List String) : IO UInt32 := do
  enableInitializersExecution
  try
    match args with
    | ["--kinds", file] =>
      let input ← IO.FS.readFile file
      let inputCtx := mkInputContext input file
      let (header, parserState, messages) ← parseHeader inputCtx
      initSearchPath (← findSysroot)
      let (env, _) ← processHeader header {} messages inputCtx (trustLevel := 0)
      let mut seen : NameSet := (kindsOf header #[]).foldl NameSet.insert {}
      let mut ps := parserState
      let commandState := Command.mkState env {} {}
      repeat
        let scope := commandState.scopes.head!
        let pmctx : ParserModuleContext := { env := commandState.env, options := scope.opts,
                                             currNamespace := scope.currNamespace, openDecls := scope.openDecls }
        let (cmd, ps', _) := parseCommand inputCtx pmctx ps {}
        ps := ps'
        if isTerminalCommand cmd then break
        seen := (kindsOf cmd #[]).foldl NameSet.insert seen
      for k in seen.toList do
        unless (k.toString.startsWith "ident.") do IO.println k
      return 0
    | kindsFile :: candidate :: moduleName :: out :: imports => compile kindsFile candidate moduleName out imports
    | _ =>
      IO.eprintln "usage: Compile.lean <allowed-kinds> <candidate.lean> <module> <out.olean> <import>..."
      return 2
  catch e =>
    IO.println s!"JUDGE-FAILED {oneLine (toString e)}"
    return 2

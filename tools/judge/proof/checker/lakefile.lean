import Lake
open Lake DSL

/-! The proof judge's two programs, built against Lean's own library alone, in the judge's image. -/
package bee_proof

@[default_target]
lean_exe bee_compile where
  root := `Compile
  supportInterpreter := true

@[default_target]
lean_exe bee_verify where
  root := `Verify
  supportInterpreter := true

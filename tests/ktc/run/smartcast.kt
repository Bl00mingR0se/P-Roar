// Smart casts: every use of a String? as a String here is one kotlinc allows.

fun fWhenSubject(s: String?) { val n = when (s) { null -> 0
 "a" -> 10
 else -> s.length }
 println(n) }

fun fWhenCond(s: String?) { val n = when { s == null -> 0
 else -> s.length }
 println(n) }

fun fWhenAnd(s: String?) { when { s != null && s.length > 1 -> println(s.length)
 else -> println(s) } }

fun fWhenReturn(s: String?) { when { s == null -> return }
 println(s.length) }

fun fAssignInNullBranch(x: String?) { var s = x
 if (s == null) { s = "x" }
 println(s.length) }

fun gOrReturn(s: String?, t: String?) { if (s == null || t == null) return
 println(s.length + t.length) }
fun fOrReturn(x: String?) { gOrReturn(x, x)
 gOrReturn(x, "zz")
 gOrReturn("q", x) }

fun fLoopVal(s: String?) { if (s == null) return
 var i = 0
 while (i < 3) { println(s.length)
 i++ } }

fun fDoContinue(x: String?) { var s = x
 var i = 0
 do { i++
 if (s == null) continue
 println(s.length) } while (i < 3) }

fun fPlusAssign(x: String?) { var s = x
 s += "b"
 println(s.length)
 println(s) }

fun fEqString(s: String?) { val t = "a"
 if (s == t) println(s.length)
 if (t == s) println(s.length + 1) }

fun fNestedFun(s: String?) { if (s != null) { println(laterNestedFun(s))
 println(s.length) } else println(laterNestedFun(s)) }
fun laterNestedFun(q: String?) = if (q == null) "none" else q + q.length

fun fIfValue(s: String?) { val n = if (s != null) s.length else 0
 val t: String = if (s == null) "n" else s
 println(n)
 println(t) }

fun fNotOr(s: String?) { if (!(s == null || s.length == 0)) println(s.length) else println(s) }

fun pickRetNullable(s: String?): String? = if (s == "a") null else s
fun fRetNullable(s: String?) { val r = pickRetNullable(s)
 println(r)
 if (r != null) println(r.length) }

fun pickInferNullable(s: String?) = if (s == "a") null else s
fun fInferNullable(s: String?) { val r = pickInferNullable(s)
 println(r ?: "nil") }

fun fTwoVarsBranches(x: String?) { var s: String? = null
 if (x != null) { s = x } else { s = "e" }
 println(s.length) }

fun pAndRhs(s: String?) { if (s != null && s.length > 0) println(s) }

fun pIfNe(s: String?) { if (s != null) println(s.length) }

fun pIfNeVar(x: String?) { var s = x
 if (s != null) println(s.length) }

fun pElseOfEq(s: String?) { if (s == null) println("n") else println(s.length) }

fun pEarlyReturn(s: String?) { if (s == null) return
 println(s.length) }

fun pNeLiteral(s: String?) { if (s == "a") println(s.length) }

fun pNotEq(s: String?) { if (!(s == null)) println(s.length) }

fun pNullablePlus(s: String?) { println(s + 1)
 println("x" + s) }

fun pOrRhs(s: String?) { if (s == null || s.length == 0) println("e") else println(s.length) }

fun pWhenBranch(s: String?) { when { s != null -> println(s.length)
 else -> println("n") } }

fun pWhenNullElse(s: String?) { when (s) { null -> println("n")
 else -> println(s.length) } }

fun pWhileCond(x: String?) { var s = x
 while (s != null) { println(s.length)
 s = null } }

fun main() {
    fWhenSubject(null); fWhenSubject("a"); fWhenSubject(""); fWhenSubject("hello")
    fWhenCond(null); fWhenCond("a"); fWhenCond(""); fWhenCond("hello")
    fWhenAnd(null); fWhenAnd("a"); fWhenAnd(""); fWhenAnd("hello")
    fWhenReturn(null); fWhenReturn("a"); fWhenReturn(""); fWhenReturn("hello")
    fAssignInNullBranch(null); fAssignInNullBranch("a"); fAssignInNullBranch(""); fAssignInNullBranch("hello")
    fOrReturn(null); fOrReturn("a"); fOrReturn(""); fOrReturn("hello")
    fLoopVal(null); fLoopVal("a"); fLoopVal(""); fLoopVal("hello")
    fDoContinue(null); fDoContinue("a"); fDoContinue(""); fDoContinue("hello")
    fPlusAssign(null); fPlusAssign("a"); fPlusAssign(""); fPlusAssign("hello")
    fEqString(null); fEqString("a"); fEqString(""); fEqString("hello")
    fNestedFun(null); fNestedFun("a"); fNestedFun(""); fNestedFun("hello")
    fIfValue(null); fIfValue("a"); fIfValue(""); fIfValue("hello")
    fNotOr(null); fNotOr("a"); fNotOr(""); fNotOr("hello")
    fRetNullable(null); fRetNullable("a"); fRetNullable(""); fRetNullable("hello")
    fInferNullable(null); fInferNullable("a"); fInferNullable(""); fInferNullable("hello")
    fTwoVarsBranches(null); fTwoVarsBranches("a"); fTwoVarsBranches(""); fTwoVarsBranches("hello")
    pAndRhs(null); pAndRhs("a"); pAndRhs(""); pAndRhs("hello")
    pIfNe(null); pIfNe("a"); pIfNe(""); pIfNe("hello")
    pIfNeVar(null); pIfNeVar("a"); pIfNeVar(""); pIfNeVar("hello")
    pElseOfEq(null); pElseOfEq("a"); pElseOfEq(""); pElseOfEq("hello")
    pEarlyReturn(null); pEarlyReturn("a"); pEarlyReturn(""); pEarlyReturn("hello")
    pNeLiteral(null); pNeLiteral("a"); pNeLiteral(""); pNeLiteral("hello")
    pNotEq(null); pNotEq("a"); pNotEq(""); pNotEq("hello")
    pNullablePlus(null); pNullablePlus("a"); pNullablePlus(""); pNullablePlus("hello")
    pOrRhs(null); pOrRhs("a"); pOrRhs(""); pOrRhs("hello")
    pWhenBranch(null); pWhenBranch("a"); pWhenBranch(""); pWhenBranch("hello")
    pWhenNullElse(null); pWhenNullElse("a"); pWhenNullElse(""); pWhenNullElse("hello")
    pWhileCond(null); pWhileCond("a"); pWhileCond(""); pWhileCond("hello")
    println("done")
}

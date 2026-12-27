#!/usr/bin/env kotlin
/* outer /* inner */ still a comment ) ] } " ' ` */
/** KDoc with ${unclosed and /* nested */ braces { */
class Box<T>(val v: T)
infix fun Int.def(x: Int) = this + x
infix fun Int.then(x: Int) = this * x
fun <T> nn(x: T & Any): T & Any = x
fun `a weird { name`() = 1
object elif { operator fun invoke(n: Int) = n }
fun switch(x: Int, f: () -> Unit) = f()
fun soft(by: Int, catch: Int, finally: Int, get: Int, set: Int, field: Int, file: Int, data: Int,
    value: Int, sealed: Int, open: Int, override: Int, lateinit: Int, suspend: Int, inline: Int,
    infix: Int, operator: Int, where: Int, import: Int,
    default: Int,
) = by + catch + finally + get + set + field + file + data + value + sealed +
    open + override + lateinit + suspend + inline + infix + operator + where + import + default
fun <T,> trailing(
    vararg: T,
): T = vararg
fun nullable(a: String ? , b: Any ?) = (a as? Any) ?: b
fun <T> bounded(x: T): T ? where T : Any = x
fun generics(a: List<List<Int>>, b: Map<String, List<Int>>, c: List<List<List<Int>>>?): Map<String, List<List<Int>>>? = null
fun elvis(a: Int?, b: Int?): Int = a ?: b ?: 0
fun maybe(x: Any?): String? = when (x) { is String ? -> "a : b"
    else -> x?.toString() ?: " ? x : y "
}
fun spaced(x: Any?): String {
    val y = x as String ? ?: "c ? d : e"
    val z = x as Int ? ; val w = " : "
    val n: List<List<Int>>
        = listOf<List<Int>>()
    return y + z + w + n
}
fun main() {
    val a = true
    val b = 2
    println("x ${if (a) { b } else { b + 1 }} y")
    println("nested ${"inner ${"deeper ${b}"} }"} done")
    println("brace in string ${listOf("}", "{", ")").joinToString("]")}")
    println("char in template ${'}'} ${'{'} ${'"'} ${'\''} \${not} \" { ( [")
    println("comment in template ${ b /* } /* } */ */ + 1 } end")
    println("""raw { ( ${b} ${"}"} $b "quotes" \ no escape""")
    println("""ends with a quote """")
    println("""two quotes """"")
    println("""multi
        line ${
            b
        } } ) """)
    println($$"""multi dollar ${not} { $$b $${b + 1} """)
    println("dollar $ alone $$ and ${'$'} { ")
    println('a' + "" + '\u0041' + 'é' + '\\' + '\'')
    val elif = 3
    val new = 4
    val case = 5
    val let = 6
    val def = 7
    println(elif + new + case + let + def)
    println(def def (b))
    println(def then (b))
    println(def and (b))
    switch(b) { println(case) }
    var x = 0
    if (a) x = 1 else x = 2
    if (b.also { var y = 0; y = 1 } == 2) x += 1
    while (x < 3) x++
    for (i in 0 until 3) { x += i; x -= 1 }
    if (x >= 1 && x <= 100 || x != 7) println(x)
    val f: (Int) -> Int = { it shl 2 }
    val g = listOf<List<Int>>(listOf(1, 2,), listOf(3))
    println(f(1) + g.size + 1 .plus(2) + 1.5e-3.toInt() + 0xFF + 0b11 + 1_000 + 2L.toInt())
    println((1..3).map { it }.filter { it >= 2 }.size>=1)
    val s = Box<List<Int>>(listOf()).v?.size ?: 0
    println(s!!.plus(x) as? Int ?: -1)
    println(a.takeIf { it }?.let { "y" })
    val pick: (Int) -> Int = {
        default: Int -> default
    }
    val (first, second,) = Pair(pick(1), 2,)
    when (first + second) {
        1, 2, -> println()
        else -> println()
    }
    println(00.5 + 01e3 + 01f + 1__0 + 1_000L + 1.5_0 + 1e1_0 + 2.5e-3F + 1e5f)
    println(0xFFuL.toString() + 0XaB + 0B1 + 1uL + 1UL + 1u + 0.toString() + 5 .toString())
    println("\t \b \n \r \' \" \\ \$ \u0041" + '\'' + '\u00e9' + "\'")
    val m: Map<Int, List<List<Int>>> = emptyMap<Int, List<List<Int>>>()
    println(m)
}

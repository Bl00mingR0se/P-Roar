// /* outer /* inner */ still a comment */ and braces inside ${ } must not end
// anything early
/* a /* b /* c */ } " ${ */ ) */
fun wrap(s: String) = "[" + s + "]"
fun main() {
    val a = true
    val b = 2
    /* fun nothing() { /* println("no") */ } */
    println("x ${if (a) { b } else { b + 1 }} y")
    println("nested ${"inner ${"deeper ${b}"} }"} done")
    println("braces ${wrap("}{)")} and ${wrap("${wrap("{")}}")}")
    println("comment ${ b /* } /* } " */ */ + 1 } end")
    println("lines ${
        when (b) {
            2 -> { "two}" }
            else -> "{other"
        }
    } end")
    println("dollar $ alone $$ and \${not} {")
}

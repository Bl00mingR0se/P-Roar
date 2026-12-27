@file:JvmName("Basics")

package demo.app

import kotlin.math.max as biggest
import demo.lib.*

/* outer /* nested { */ still a comment */
internal const val TAG = "x { } ${biggest(1, "}".length)} end"
val raw = """ a "quoted" } ${"inner }"} """"
private var counter: Int = 0

sealed interface Shape
fun interface Listener { fun on(event: String) }

data class Point(val x: Int, var y: Int = 0, label: String = "p") : Shape

enum class Color(val rgb: Int) {
    RED(1), GREEN(2) {
        override fun toString() = "g"
    };

    companion object {
        fun parse(s: String): Color = values().first { it.name == s }
    }
}

class Repo @Inject constructor(private val db: Db) : Base(), Closeable by db {
    val items: MutableList<Map<String, Int>> by lazy { mutableListOf() }
    var size: Int = 0
        get() = items.size
        private set

    constructor() : this(Db())

    init {
        val local = 1
    }

    companion object Factory

    object Nested {
        @Volatile var cache: Any? = null
    }

    inner class Cursor<out T : Any> where T : Comparable<T>

    suspend fun <T> List<T>.pick(predicate: (T) -> Boolean, fallback: T? = null): T? = firstOrNull(predicate) ?: fallback

    fun listen(block: @Composable RowScope.(Int) -> Unit): (Int) -> Unit = loop@ {
        val inside = object : Listener { override fun on(event: String) {} }
        return@loop
    }
}

typealias Handler = (String) -> Unit

private fun String?.orDash() = this ?: "-"
val anything = Repo::class.java

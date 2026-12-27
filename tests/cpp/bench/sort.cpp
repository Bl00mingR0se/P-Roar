extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// pointers, swaps and recursion
void sort(long *lo, long *hi) {
    if (hi - lo < 2) return;
    long pivot = lo[(hi - lo) / 2];
    long *i = lo, *j = hi - 1;
    while (i <= j) {
        while (*i < pivot) i++;
        while (*j > pivot) j--;
        if (i <= j) { long t = *i; *i = *j; *j = t; i++; j--; }
    }
    sort(lo, j + 1);
    sort(i, hi);
}
long data[600000];
int main() {
    unsigned long seed = 12345, sum = 0;
    for (int round = 0; round < 3; round++) {
        for (int i = 0; i < 600000; i++) { seed = seed * 6364136223846793005UL + 1442695040888963407UL; data[i] = static_cast<long>(seed >> 20); }
        sort(data, data + 600000);
        for (int i = 0; i < 600000; i += 1000) sum = sum * 31 + data[i];
    }
    show(sum);
    return 0;
}

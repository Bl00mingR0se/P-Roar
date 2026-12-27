extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// float arrays
float a[100000], b[100000];
int main() {
    for (int i = 0; i < 100000; i++) a[i] = (i % 97) * 0.25f;
    for (int round = 0; round < 100; round++) {
        for (int i = 1; i < 99999; i++) b[i] = (a[i - 1] + a[i] * 2.0f + a[i + 1]) * 0.25f;
        for (int i = 1; i < 99999; i++) a[i] = b[i] + 0.001f;
    }
    float total = 0;
    for (int i = 0; i < 100000; i++) total += a[i];
    show(static_cast<unsigned long>(total));
    return 0;
}

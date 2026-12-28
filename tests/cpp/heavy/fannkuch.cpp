extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
int perm[16], p1[16], cnt[16];
int main() {
    int n = 11, r = n, flips = 0, sum = 0, odd = 0;
    for (int i = 0; i < n; i++) p1[i] = i;
    while (1) {
        while (r != 1) { cnt[r - 1] = r; r--; }
        for (int i = 0; i < n; i++) perm[i] = p1[i];
        int f = 0, k = perm[0];
        while (k != 0) {
            for (int i = 0, j = k; i < j; i++, j--) { int t = perm[i]; perm[i] = perm[j]; perm[j] = t; }
            f++; k = perm[0];
        }
        if (f > flips) flips = f;
        sum += odd ? -f : f;
        odd = 1 - odd;
        while (1) {
            if (r == n) { show(sum); show(flips); return 0; }
            int p0 = p1[0];
            for (int i = 0; i < r; i++) p1[i] = p1[i + 1];
            p1[r] = p0;
            cnt[r]--;
            if (cnt[r] > 0) break;
            r++;
        }
    }
}

# Code generators (KSP, kapt, data binding, Parcelize)

What EVLC uses, with file lists in `../data/`:

| Feature | Use in EVLC |
|---|---|
| Room | 13 @Entity, 13 @Dao, 2 @Database, 14 @TypeConverter (27 files) |
| Hilt / Dagger | 12 @AndroidEntryPoint, 7 @HiltViewModel, 10 @Inject (24 files) |
| Moshi | @Json only, no @JsonClass (8 files) |
| Parcelize / Serializable | 3 / 11 (5 files) |
| Data binding | 90 layouts, about 548 expressions, 26 @BindingAdapter |
| Compose | 45 files with @Composable |

Counts are text matches. These lists were regenerated here: the ones in your
evlc-needs.zip were empty because `\b` did not match in your `git grep`. Use
`grep -E` on file contents, or `git grep -w`, in Termux.

Moshi without @JsonClass may need no code generation (reflection adapters);
check how the adapters are built before writing a generator.

Start with Parcelize (smallest), then Room, then Hilt, then data binding. The
processors' own sources and their generated output were not downloaded. Get
expected output from a real Gradle build in CI (`build/generated`).

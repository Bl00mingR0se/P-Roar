# Workflow

Rules: never commit to `main`. Work goes to `T2`. CI green is not approval:
merge to `main` only after you say all green.

## Once

    pkg install git gh python
    gh auth login
    git clone https://github.com/Bl00mingR0se/P-Roar && cd P-Roar
    git switch T2

## The compiler

CI uses the Inquisition v2.0.0-preview release. Same on the phone:

    mkdir -p ~/inq && cd ~/inq
    gh release download v2.0.0-preview -R Bl00mingR0se/Inquisition-language -p 'inq-arm64-*' -p SHA256SUMS.txt
    echo "502242ba38489ae3d0f9dc235ff9ee3f9b0035d21a8d0ec1149b492572b5c668  SHA256SUMS.txt" | sha256sum -c
    diff <(grep "  inq-arm64-" SHA256SUMS.txt | sort -k2) <(sha256sum inq-arm64-* | sort -k2) && echo verified
    for k in checker lex parse driver; do mv inq-arm64-$k inq_$k; done
    mv inq-arm64-emit inq_arm64; chmod +x inq_*

Stop if either check fails. Run the compiler from its own folder, with full paths:

    cd ~/inq && ./inq_driver --emit-arm64 ~/P-Roar/tools/proar_dex.inq ~/proar_dex

## Each change

    cd ~/P-Roar && git pull --ff-only
    # edit
    python3 tests/check_precedence.py tools/NAME.inq
    python3 tests/cc1/check_names.py tools/NAME.inq
    # compile, run the module's test
    git status            # only your files?
    git diff              # read every line
    git add FILES         # never "git add -A"
    git commit -m "proar_NAME: what changed and why"
    git push origin T2
    gh run watch          # then, if red:
    gh run view RUN_ID --log-failed

The CI workflow is `.github/workflows/build_proar.yml`. A new tool also goes in
its "Emit all" list, and a new test needs a step, or CI never runs it.

One change per commit. Fix the first real error, not the symptom.

FROM ubuntu:24.04
ENV LD_LIBRARY_PATH=/opt/l7/lib
WORKDIR /opt/l7
COPY . .
RUN chmod +x llvm-bolt workload baseline run-case run-case-checked prepare.sh run-case.sh smoke.sh
RUN chmod 0444 372011.db 372012.db 372013.db mismatch-small.db
RUN ./prepare.sh
RUN sh fixed.sh build
RUN sh swap-build.sh && chmod 0444 measurements/exchange/*.db
USER 65534:65534
ENTRYPOINT ["./smoke.sh"]

FROM ubuntu:24.04
ENV LD_LIBRARY_PATH=/opt/l7/lib
WORKDIR /opt/l7
COPY . .
RUN chmod +x llvm-bolt workload baseline run-case prepare.sh run-case.sh smoke.sh
RUN ./prepare.sh
ENTRYPOINT ["./smoke.sh"]

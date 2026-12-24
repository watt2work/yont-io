FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7 AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake curl ca-certificates postgresql-server-dev-17 libssl-dev libgeos-dev libproj-dev libjson-c-dev libxml2-dev libprotobuf-c-dev protobuf-c-compiler libtool automake autoconf pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN curl -fLsS https://codeload.github.com/timescale/timescaledb/tar.gz/692795d0cf7126e816d1f30b323f24b1473d82e9 | tar xz --strip-components=1 && cmake -S . -B out -DAPACHE_ONLY=ON -DUSE_TELEMETRY=OFF -DREGRESS_CHECKS=OFF -DTAP_CHECKS=OFF -DCMAKE_BUILD_TYPE=Release && cmake --build out --parallel 2 && DESTDIR=/stage cmake --install out
WORKDIR /vector
RUN curl -fLsS https://codeload.github.com/pgvector/pgvector/tar.gz/778dacf20c07caf904557a88705142631818d8cb | tar xz --strip-components=1 && make -j2 OPTFLAGS="" && make DESTDIR=/stage install
WORKDIR /postgis
RUN curl -fLsS https://codeload.github.com/postgis/postgis/tar.gz/a198c923dfc472a8c3be2e48bb1562793a703599 | tar xz --strip-components=1 && ./autogen.sh && ./configure --without-raster --without-sfcgal --without-address-standardizer && make -j1 && make DESTDIR=/stage install
FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7
RUN apt-get update && apt-get install -y --no-install-recommends libgeos-c1t64=3.15.1-1.pgdg12+1 libproj25 libjson-c5 libxml2 libprotobuf-c1 && rm -rf /var/lib/apt/lists/*
COPY --from=build /stage/ /
COPY extensions.sql /docker-entrypoint-initdb.d/10-extensions.sql
# jit=off: cost estimates over a hypertable's many chunks are far too high, so short reads were compiled first.
# Compiling took seconds on the single core this server has (28 of 46 s for one page of a battery block).
CMD ["postgres", "-c", "shared_preload_libraries=timescaledb", "-c", "timescaledb.max_background_workers=0", "-c", "jit=off"]

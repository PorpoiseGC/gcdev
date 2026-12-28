# devkitPPC and libogc2, pinned, with the compiler on PATH so `docker exec` finds it
FROM ghcr.io/extremscorner/libogc2@sha256:c11c7cee5e18b4a4a9b4c791f7acda78400ee5dcd55cb7c37faefde6bad14acb
ENV PATH="/opt/devkitpro/devkitPPC/bin:/opt/devkitpro/tools/bin:/opt/devkitpro/portlibs/ppc/bin:${PATH}"
RUN git config --global --add safe.directory '*'

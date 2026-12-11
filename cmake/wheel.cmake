# Legacy MD link files packaged by the Windows wheel.
set(lib "${CMAKE_INSTALL_PREFIX}/lib")
set(root "${lib}/plumed")
set(kernel "${lib}/plumedKernel.lib")
set(fortran "${root}/fortran/plumed.f90")
file(
  WRITE "${root}/src/lib/Plumed.inc"
  "PLUMED_STATIC_LOAD=${kernel}\nPLUMED_STATIC_DEPENDENCIES=${kernel}\nPLUMED_FORTRAN=${fortran}\n"
)
file(
  WRITE "${root}/src/lib/Plumed.cmake"
  "set(PLUMED_STATIC_LOAD \"${kernel}\")\nset(PLUMED_STATIC_DEPENDENCIES \"${kernel}\")\nset(PLUMED_FORTRAN \"${fortran}\")\n"
)

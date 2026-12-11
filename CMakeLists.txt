cmake_minimum_required(VERSION 3.24)
file(STRINGS VERSION.txt plumed_version REGEX "^[0-9]")
string(REGEX MATCH "^[0-9]+\\.[0-9]+\\.[0-9]+" plumed_release
             "${plumed_version}")
project(
  plumed
  VERSION "${plumed_release}"
  LANGUAGES C CXX)

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)
include(CheckCXXSourceCompiles)
include(CheckLanguage)

if(NOT CMAKE_BUILD_TYPE
   AND NOT CMAKE_CONFIGURATION_TYPES
   AND CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR)
  set(CMAKE_BUILD_TYPE
      "Release"
      CACHE STRING "Build type" FORCE)
endif()

option(BUILD_SHARED_LIBS "Build a shared library" ON)
option(PLUMED_ENABLE_ASMJIT "Use the bundled expression compiler" ON)
option(PLUMED_MSVC_DEBUG_INFO
       "Include MSVC debug information in optimized builds" OFF)
set(PLUMED_MODULES
    reset
    CACHE STRING "Modules, e.g. none:+colvar:+bias")
set(PLUMED_MODULE_PLACEMENT
    ""
    CACHE STRING "Module placement, e.g. fourier=kernel")
set(PLUMED_GPU_BACKEND
    AUTO
    CACHE STRING "GPU compiler: AUTO, CUDA, HIP, or OFF")
set_property(CACHE PLUMED_GPU_BACKEND PROPERTY STRINGS AUTO CUDA HIP OFF)

set(PLUMED_ENABLE_MPI
    OFF
    CACHE STRING "Enable MPI: AUTO, ON, or OFF")
set(plumed_features
    MPI
    THREAD_MPI
    OPENMP
    ZLIB
    BLAS
    LAPACK
    HDF5
    CHEMFILES
    FFTW
    BOOST
    TORCH
    METATOMIC
    ITENSOR
    KENREF
    PYTHON)
foreach(feature IN LISTS plumed_features)
  set(PLUMED_ENABLE_${feature}
      AUTO
      CACHE STRING "Enable ${feature}: AUTO, ON, or OFF")
  set_property(CACHE PLUMED_ENABLE_${feature} PROPERTY STRINGS AUTO ON OFF)
  if(NOT PLUMED_ENABLE_${feature} MATCHES "^(AUTO|ON|OFF)$")
    message(FATAL_ERROR "PLUMED_ENABLE_${feature} must be AUTO, ON, or OFF")
  endif()
endforeach()

# Resolve AUTO in this directory without changing the user's cache entry.
function(plumed_resolve feature)
  if(PLUMED_ENABLE_${feature} AND (${ARGN}))
    set(PLUMED_ENABLE_${feature}
        ON
        PARENT_SCOPE)
  elseif(PLUMED_ENABLE_${feature} STREQUAL ON)
    message(
      FATAL_ERROR "PLUMED_ENABLE_${feature}=ON requires ${feature} support")
  else()
    set(PLUMED_ENABLE_${feature}
        OFF
        PARENT_SCOPE)
  endif()
endfunction()

if(PLUMED_ENABLE_MPI)
  find_package(MPI QUIET COMPONENTS C)
endif()
plumed_resolve(MPI MPI_C_FOUND)
if(PLUMED_ENABLE_MPI AND PLUMED_ENABLE_THREAD_MPI STREQUAL ON)
  message(FATAL_ERROR "Native MPI and thread-MPI are mutually exclusive")
endif()
plumed_resolve(THREAD_MPI NOT PLUMED_ENABLE_MPI)
if(PLUMED_ENABLE_THREAD_MPI)
  find_package(Threads REQUIRED)
endif()

if(PLUMED_ENABLE_OPENMP)
  find_package(OpenMP QUIET COMPONENTS CXX)
endif()
plumed_resolve(OPENMP OpenMP_CXX_FOUND)
if(PLUMED_ENABLE_ZLIB)
  find_package(ZLIB QUIET)
endif()
plumed_resolve(ZLIB ZLIB_FOUND)
if(PLUMED_ENABLE_BLAS)
  set(BLA_SIZEOF_INTEGER 4)
  find_package(BLAS QUIET)
endif()
plumed_resolve(BLAS BLAS_FOUND)
if(PLUMED_ENABLE_BLAS AND PLUMED_ENABLE_LAPACK)
  find_package(LAPACK QUIET)
endif()
plumed_resolve(LAPACK PLUMED_ENABLE_BLAS AND LAPACK_FOUND)
if(PLUMED_ENABLE_HDF5)
  find_package(HDF5 QUIET COMPONENTS C)
endif()
plumed_resolve(HDF5 HDF5_FOUND)
if(PLUMED_ENABLE_CHEMFILES)
  find_package(chemfiles 0.10 QUIET CONFIG)
endif()
plumed_resolve(CHEMFILES chemfiles_FOUND)
if(PLUMED_ENABLE_BOOST)
  find_package(Boost QUIET CONFIG COMPONENTS serialization)
endif()
plumed_resolve(BOOST Boost_FOUND)
if(PLUMED_ENABLE_TORCH)
  find_package(Torch QUIET CONFIG)
endif()
plumed_resolve(TORCH Torch_FOUND AND TARGET torch)

find_package(PkgConfig QUIET)
if(PkgConfig_FOUND)
  if(PLUMED_ENABLE_FFTW)
    pkg_check_modules(FFTW QUIET IMPORTED_TARGET fftw3)
  endif()
  if(PLUMED_ENABLE_TORCH AND PLUMED_ENABLE_METATOMIC)
    pkg_check_modules(METATOMIC QUIET IMPORTED_TARGET metatomic_torch
                      metatensor_torch metatensor)
  endif()
  if(PLUMED_ENABLE_KENREF)
    pkg_check_modules(KENREF QUIET IMPORTED_TARGET kenref_plumed
                      "kenref_core>=2.0.0")
  endif()
endif()
plumed_resolve(FFTW PkgConfig_FOUND AND FFTW_FOUND)
plumed_resolve(METATOMIC PkgConfig_FOUND AND PLUMED_ENABLE_TORCH AND
               METATOMIC_FOUND)
plumed_resolve(KENREF PkgConfig_FOUND AND KENREF_FOUND)
if(PLUMED_ENABLE_HDF5 AND PLUMED_ENABLE_ITENSOR)
  list(PREPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
  find_package(ITensor QUIET)
endif()
plumed_resolve(ITENSOR PLUMED_ENABLE_HDF5 AND ITensor_FOUND)

# pycv uses dlopen and dladdr directly to keep the interpreter loaded.
if(UNIX AND PLUMED_ENABLE_PYTHON)
  set(Python3_USE_STATIC_LIBS OFF)
  find_package(Python3 QUIET COMPONENTS Interpreter Development.Embed)
  if(Python3_FOUND AND NOT Python3_FREE_THREADED)
    find_package(pybind11 3.0 QUIET CONFIG)
    if(pybind11_FOUND AND TARGET pybind11::embed)
      set(plumed_python_version
          "${Python3_VERSION_MAJOR}.${Python3_VERSION_MINOR}")
    endif()
  endif()
endif()
plumed_resolve(PYTHON plumed_python_version)

if(NOT PLUMED_GPU_BACKEND MATCHES "^(AUTO|CUDA|HIP|OFF)$")
  message(FATAL_ERROR "PLUMED_GPU_BACKEND must be AUTO, CUDA, HIP, or OFF")
endif()
foreach(language CUDA HIP)
  if(NOT plumed_gpu_language AND PLUMED_GPU_BACKEND MATCHES
                                 "^(AUTO|${language})$")
    check_language(${language})
    if(CMAKE_${language}_COMPILER)
      enable_language(${language})
      set(plumed_gpu_language ${language})
    endif()
  endif()
endforeach()
if(PLUMED_GPU_BACKEND MATCHES "^(CUDA|HIP)$" AND NOT plumed_gpu_language)
  message(
    FATAL_ERROR "The requested ${PLUMED_GPU_BACKEND} compiler is unavailable")
endif()

add_subdirectory(src)

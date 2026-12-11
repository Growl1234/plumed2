include(CMakeSources.cmake)

set(CMAKE_REQUIRED_LIBRARIES "${CMAKE_DL_LIBS}")
check_cxx_source_compiles(
  "#include <dlfcn.h>\nint main() { dlopen(nullptr, RTLD_NOW); }" plumed_dlopen)
check_cxx_source_compiles(
  "#include <dlfcn.h>\nint main() { Dl_info info; dladdr((void*)&main, &info); }"
  plumed_dladdr)
check_cxx_source_compiles(
  "#include <dlfcn.h>\nint main() { dlsym(RTLD_DEFAULT, \"main\"); }"
  plumed_rtld_default)
unset(CMAKE_REQUIRED_LIBRARIES)
check_cxx_source_compiles(
  "#include <execinfo.h>\nint main() { void* p[1]; backtrace(p, 1); }"
  plumed_execinfo)
check_cxx_source_compiles(
  "#include <spawn.h>\n#include <sys/wait.h>\nint main() { waitid(P_PID, 0, nullptr, WEXITED | WNOWAIT); }"
  plumed_subprocess)
include("${PROJECT_SOURCE_DIR}/cmake/modules.cmake")

set(plumed_output "${PROJECT_BINARY_DIR}")
if(CMAKE_CONFIGURATION_TYPES)
  string(APPEND plumed_output "/$<CONFIG>")
endif()
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${plumed_output}/${CMAKE_INSTALL_BINDIR}")
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${plumed_output}/${CMAKE_INSTALL_LIBDIR}")
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${plumed_output}/${CMAKE_INSTALL_LIBDIR}")
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_BUILD_RPATH_USE_ORIGIN ON)
file(RELATIVE_PATH lib_from_bin "${CMAKE_INSTALL_FULL_BINDIR}"
     "${CMAKE_INSTALL_FULL_LIBDIR}")
if(APPLE)
  set(CMAKE_INSTALL_RPATH "@loader_path;@loader_path/${lib_from_bin}")
elseif(UNIX)
  set(CMAKE_INSTALL_RPATH "$ORIGIN;$ORIGIN/${lib_from_bin}")
endif()

set(config_dir
    "${CMAKE_CURRENT_BINARY_DIR}/$<IF:$<BOOL:$<CONFIG>>,$<CONFIG>,NOCONFIG>")
add_library(plumed config/Config.cpp wrapper/PlumedStatic.cpp)
add_library(PLUMED::plumed ALIAS plumed)
set_target_properties(
  plumed
  PROPERTIES POSITION_INDEPENDENT_CODE ON
             VERSION ${PROJECT_VERSION}
             SOVERSION ${PROJECT_VERSION_MAJOR})
target_compile_features(plumed PUBLIC cxx_std_17)
target_include_directories(
  plumed
  PRIVATE "${config_dir}" "${CMAKE_CURRENT_BINARY_DIR}"
          "${CMAKE_CURRENT_SOURCE_DIR}/config"
          "${CMAKE_CURRENT_SOURCE_DIR}/thread_mpi"
  PUBLIC "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
target_sources(
  plumed PUBLIC FILE_SET HEADERS BASE_DIRS "${CMAKE_CURRENT_SOURCE_DIR}" FILES
                ${plumed_headers})
# Config.inc.in already supports locating resources next to a relocated library.
set_source_files_properties(config/Config.cpp PROPERTIES COMPILE_DEFINITIONS
                                                         __PLUMED_PIP_BUNDLE=1)
target_link_libraries(plumed PRIVATE ${CMAKE_DL_LIBS})
target_compile_definitions(
  plumed PUBLIC __PLUMED_MPIWRAP=1 __PLUMED_WRAPPER_LIBCXX11=1
                LEPTON_BUILDING_STATIC_LIBRARY)
foreach(feature dlopen dladdr rtld_default execinfo subprocess)
  if(plumed_${feature})
    string(TOUPPER "${feature}" feature)
    target_compile_definitions(plumed PUBLIC __PLUMED_HAS_${feature}=1)
  endif()
endforeach()
if(PLUMED_ENABLE_ASMJIT AND CMAKE_SYSTEM_PROCESSOR MATCHES
                            "^(x86_64|AMD64|amd64|aarch64|arm64|ARM64)$")
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_ASMJIT=1)
endif()

if(PLUMED_ENABLE_MPI)
  # A C++-only consumer has MPI::MPI_CXX for the same C API.
  target_link_libraries(
    plumed PUBLIC "$<IF:$<TARGET_EXISTS:MPI::MPI_C>,MPI::MPI_C,MPI::MPI_CXX>")
  # PLUMED uses the MPI C API, including when compiled as C++.
  target_compile_definitions(
    plumed PUBLIC __PLUMED_HAS_MPI=1 OMPI_SKIP_MPICXX=1 MPICH_SKIP_MPICXX=1)
elseif(PLUMED_ENABLE_THREAD_MPI)
  target_link_libraries(plumed PRIVATE Threads::Threads)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_THREAD_MPI=1)
  target_compile_definitions(plumed PRIVATE SIZEOF_LONG_LONG_INT)
  if(WIN32)
    target_compile_definitions(plumed PRIVATE THREAD_WINDOWS)
  else()
    target_compile_definitions(plumed PRIVATE THREAD_PTHREADS HAVE_UNISTD_H
                                              HAVE_SYS_TIME_H HAVE_PTHREAD_H)
  endif()
endif()

if(PLUMED_ENABLE_ZLIB)
  target_link_libraries(plumed PRIVATE ZLIB::ZLIB)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_ZLIB=1)
endif()
if(PLUMED_ENABLE_LAPACK)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_EXTERNAL_LAPACK=1)
endif()
if(PLUMED_ENABLE_BLAS)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_EXTERNAL_BLAS=1)
endif()
if(PLUMED_ENABLE_HDF5)
  target_link_libraries(plumed PRIVATE HDF5::HDF5)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_LIBHDF5=1)
endif()
if(PLUMED_ENABLE_CHEMFILES)
  target_link_libraries(plumed PRIVATE chemfiles)
  target_compile_definitions(plumed PUBLIC __PLUMED_HAS_LIBCHEMFILES=1)
endif()

set(extensions)
set(plumed_module_features)
set(abi_sources config/Config.cpp config/Config.inc.in wrapper/PlumedStatic.cpp
                cltools/completion.sh)
if(plumed_extensions AND NOT Python3_EXECUTABLE)
  find_program(Python3_EXECUTABLE NAMES python3 REQUIRED)
endif()
foreach(module IN LISTS plumed_builtin plumed_extensions)
  set(target plumed)
  list(APPEND abi_sources ${plumed_${module}_sources})
  if(module IN_LIST plumed_extensions)
    set(target plumed-ext-${module})
    add_library(${target} SHARED "${config_dir}/${module}-identity.cpp")
    target_link_libraries(${target} PRIVATE PLUMED::plumed)
    list(APPEND extensions ${target})
    foreach(dep IN LISTS plumed_${module}_use)
      if(dep IN_LIST plumed_extensions)
        target_link_libraries(${target} PRIVATE plumed-ext-${dep})
      endif()
    endforeach()
  endif()

  target_sources(${target} PRIVATE ${plumed_${module}_sources})
  foreach(requirement IN LISTS plumed_${module}_requires)
    list(APPEND plumed_module_features ${plumed_required_${requirement}})
    target_compile_definitions(${target} PUBLIC __PLUMED_HAS_${requirement}=1)
    if(requirement STREQUAL "BOOST_SERIALIZATION")
      target_link_libraries(${target} PRIVATE Boost::serialization)
    elseif(requirement STREQUAL "FFTW")
      target_link_libraries(${target} PRIVATE PkgConfig::FFTW)
    elseif(requirement STREQUAL "KENREF")
      target_link_libraries(${target} PRIVATE PkgConfig::KENREF)
      target_compile_definitions(${target} PRIVATE KENREF_DOUBLE)
    elseif(requirement STREQUAL "LIBHDF5")
      target_link_libraries(${target} PRIVATE HDF5::HDF5)
    elseif(requirement STREQUAL "LIBITENSOR")
      target_link_libraries(${target} PRIVATE ITensor::itensor)
      target_compile_features(${target} PRIVATE cxx_std_20)
    elseif(requirement STREQUAL "LIBMETATOMIC")
      target_link_libraries(${target} PRIVATE PkgConfig::METATOMIC)
    elseif(requirement STREQUAL "LIBTORCH")
      target_link_libraries(${target} PRIVATE torch)
      set(plumed_torch_flags "${TORCH_CXX_FLAGS}")
    elseif(requirement STREQUAL "PYTHON_EMBED")
      target_link_libraries(${target} PRIVATE pybind11::embed ${CMAKE_DL_LIBS})
    endif()
  endforeach()
  if(plumed_${module}_toolchain STREQUAL "cuda")
    set_source_files_properties(${plumed_${module}_sources}
                                PROPERTIES LANGUAGE ${plumed_gpu_language})
    target_compile_definitions(
      ${target} PRIVATE __PLUMED_HAS_${plumed_gpu_language}=1
                        $<$<COMPILE_LANGUAGE:HIP>:__HIP__=1>)
    set_target_properties(${target} PROPERTIES CUDA_STANDARD 17 HIP_STANDARD 17)
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
      target_link_options(${target} PRIVATE "LINKER:-z,nodelete")
    endif()
  endif()
endforeach()

# Torch's C++ ABI must agree across the kernel/extension boundary.
if(plumed_torch_flags)
  separate_arguments(torch_flags NATIVE_COMMAND "${plumed_torch_flags}")
  target_compile_options(plumed PUBLIC ${torch_flags})
endif()
foreach(target plumed ${extensions})
  if(PLUMED_ENABLE_OPENMP)
    target_link_libraries(${target} PRIVATE OpenMP::OpenMP_CXX)
  endif()
  if(PLUMED_ENABLE_LAPACK)
    target_link_libraries(${target} PRIVATE LAPACK::LAPACK)
  endif()
  if(PLUMED_ENABLE_BLAS)
    target_link_libraries(${target} PRIVATE BLAS::BLAS)
  endif()
endforeach()

add_executable(plumed-cli main/main.cpp)
set_target_properties(plumed-cli PROPERTIES OUTPUT_NAME "${PROJECT_NAME}")
target_link_libraries(plumed-cli PRIVATE PLUMED::plumed)
if(MSVC)
  foreach(target plumed plumed-cli ${extensions})
    target_compile_options(
      ${target}
      PRIVATE /utf-8
              "$<$<COMPILE_LANGUAGE:CXX>:/permissive-;/EHsc;/Zc:__cplusplus>")
    if(PLUMED_MSVC_DEBUG_INFO)
      target_compile_options(${target} PRIVATE /Z7)
      target_link_options(${target} PRIVATE /DEBUG /OPT:REF /OPT:ICF)
    endif()
  endforeach()
  set_target_properties(plumed-cli PROPERTIES PDB_NAME plumed-cli)
  target_sources(plumed-cli
                 PRIVATE "${PROJECT_SOURCE_DIR}/cmake/plumed.manifest")
  target_link_options(plumed-cli PRIVATE /STACK:8388608)
endif()
if(WIN32)
  set_source_files_properties(
    wrapper/PlumedStatic.cpp PROPERTIES COMPILE_DEFINITIONS
                                        __PLUMED_HAS_DLOPEN=1)
  if(BUILD_SHARED_LIBS)
    target_sources(plumed PRIVATE "${PROJECT_SOURCE_DIR}/cmake/plumed.def")
  endif()
endif()
if(NOT BUILD_SHARED_LIBS)
  # Actions register from static initializers, including in unreferenced objects.
  # Force the archive into the link while preserving its ordinary dependencies.
  set(archive "$<TARGET_FILE:PLUMED::plumed>")
  if(APPLE)
    target_link_options(plumed INTERFACE
                        "LINKER:SHELL:-force_load \"${archive}\"")
  elseif(MSVC)
    target_link_options(plumed INTERFACE "/WHOLEARCHIVE:${archive}")
  else()
    target_link_options(plumed INTERFACE "LINKER:--push-state,--whole-archive"
                        "${archive}" "LINKER:--pop-state")
  endif()
  if(NOT WIN32)
    set_target_properties(plumed-cli PROPERTIES ENABLE_EXPORTS ON)
  endif()
endif()

# A change to an ABI input invalidates both the kernel and extension identities.
get_target_property(plumed_definitions plumed INTERFACE_COMPILE_DEFINITIONS)
list(REMOVE_DUPLICATES plumed_definitions)
set(abi_inputs ${abi_sources} ${plumed_headers})
if(plumed_extensions)
  list(APPEND abi_inputs ../extensions/symbols.py ../extensions/features.py)
endif()
list(REMOVE_DUPLICATES abi_inputs)
set_property(
  DIRECTORY
  APPEND
  PROPERTY CMAKE_CONFIGURE_DEPENDS ${abi_inputs})
set(abi
    "${plumed_version};${CMAKE_SYSTEM_NAME};${CMAKE_SYSTEM_PROCESSOR};${CMAKE_CXX_COMPILER_ID};${CMAKE_CXX_COMPILER_VERSION};${CMAKE_CXX_STANDARD};${plumed_builtin};${plumed_definitions}"
)
foreach(file IN LISTS abi_inputs)
  file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${file}" digest)
  string(APPEND abi "\n${file}:${digest}")
endforeach()

set(resource_dir "${CMAKE_INSTALL_LIBDIR}/${PROJECT_NAME}")
set(PLUMED_ROOT "${CMAKE_INSTALL_FULL_LIBDIR}/${PROJECT_NAME}")
set(program_name "${PROJECT_NAME}")
set(includedir "${CMAKE_INSTALL_FULL_INCLUDEDIR}")
set(htmldir "${CMAKE_INSTALL_FULL_DOCDIR}")
set(ISINSTALLED true)
string(REGEX REPLACE "^\\." "" SOEXT "${CMAKE_SHARED_LIBRARY_SUFFIX}")
list(JOIN plumed_builtin " " plumed_builtin_names)
list(TRANSFORM plumed_definitions PREPEND "-D" OUTPUT_VARIABLE flags)
list(JOIN flags " " plumed_cppflags)
set(plumed_config_status "has cregex on\n")
foreach(definition IN LISTS plumed_definitions)
  if(definition MATCHES "^__PLUMED_HAS_([A-Z0-9_]+)=1$")
    string(TOLOWER "${CMAKE_MATCH_1}" feature)
    string(APPEND plumed_config_status "has ${feature} on\n")
  endif()
endforeach()
if(PLUMED_ENABLE_MPI)
  string(APPEND plumed_config_status "has real_mpi on\n")
elseif(PLUMED_ENABLE_THREAD_MPI)
  string(APPEND plumed_config_status "has mpi on\n")
endif()
foreach(module IN LISTS plumed_modules)
  if(module IN_LIST plumed_builtin)
    string(APPEND plumed_config_status "module ${module} on\n")
  else()
    string(APPEND plumed_config_status "module ${module} off\n")
  endif()
endforeach()

set(plumed_shared_flag "-shared")
if(APPLE)
  set(plumed_shared_flag "-dynamiclib")
  if(NOT BUILD_SHARED_LIBS)
    string(APPEND plumed_shared_flag " -undefined dynamic_lookup")
  endif()
endif()
set(numeric_libraries)
foreach(feature LAPACK BLAS)
  if(PLUMED_ENABLE_${feature})
    list(APPEND numeric_libraries ${${feature}_LIBRARIES})
  endif()
endforeach()
list(JOIN numeric_libraries " " plumed_numeric_flags)
set(plumed_mklib_libraries "${plumed_numeric_flags}")
set(plumed_library
    "${CMAKE_SHARED_LIBRARY_PREFIX}${PROJECT_NAME}${CMAKE_SHARED_LIBRARY_SUFFIX}"
)
if(BUILD_SHARED_LIBS)
  string(APPEND plumed_mklib_libraries " \"$PLUMED_ROOT/../${plumed_library}\"")
endif()
string(REPLACE "'" "'\"'\"'" plumed_shell_compiler "${CMAKE_CXX_COMPILER}")
set(plumed_shell_compiler "'${plumed_shell_compiler}'")
set(plumed_link_flags "")
set(plumed_openmp_flags "")
if(PLUMED_ENABLE_OPENMP)
  set(plumed_openmp_flags "${OpenMP_CXX_FLAGS}")
  set(plumed_link_flags "${plumed_openmp_flags}")
  if(APPLE)
    list(JOIN OpenMP_CXX_LIBRARIES " " plumed_link_flags)
  endif()
endif()
get_target_property(plugin_standard plumed CXX_STANDARD)
if(NOT plugin_standard OR plugin_standard LESS 17)
  set(plugin_standard 17)
endif()
set(script_names
    config
    mklib
    mkmpi
    newcv
    partial_tempering
    patch
    selector
    vim2html)
set(scripts)
foreach(script IN LISTS script_names)
  list(APPEND scripts "${PROJECT_SOURCE_DIR}/scripts/${script}.sh")
endforeach()
foreach(directory CMAKE_INSTALL_BINDIR CMAKE_INSTALL_LIBDIR
                  CMAKE_INSTALL_INCLUDEDIR)
  if(IS_ABSOLUTE "${${directory}}")
    message(FATAL_ERROR "${directory} must be relative to CMAKE_INSTALL_PREFIX")
  endif()
endforeach()
include("${PROJECT_SOURCE_DIR}/cmake/headers.cmake")
set(catalogue_sources)
foreach(module IN LISTS plumed_modules)
  list(APPEND catalogue_sources ${plumed_${module}_sources})
endforeach()
set_property(
  DIRECTORY
  APPEND
  PROPERTY CMAKE_CONFIGURE_DEPENDS ${catalogue_sources} ${scripts}
           ../VERSION.txt ../patches/patch.sh maketools/make-scripts-options.sh)
plumed_catalogue("${CMAKE_CURRENT_BINARY_DIR}" ${catalogue_sources})
foreach(name PlumedMain GREX CLToolMain)
  plumed_commands(${name})
endforeach()

file(READ cltools/completion.sh completion)
plumed_bytes(completion.h "${completion}")
set(options "\n")
find_program(plumed_bash bash)
if(CMAKE_HOST_UNIX AND plumed_bash)
  execute_process(
    COMMAND "${plumed_bash}" ../maketools/make-scripts-options.sh
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/cltools"
    OUTPUT_VARIABLE options COMMAND_ERROR_IS_FATAL ANY)
endif()
plumed_bytes(completion-scripts.h "${options}")

execute_process(
  COMMAND git describe --long --dirty --always
  WORKING_DIRECTORY "${PROJECT_SOURCE_DIR}"
  OUTPUT_VARIABLE plumed_git
  OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
if(NOT plumed_git)
  set(plumed_git Unknown)
endif()
configure_file("${PROJECT_SOURCE_DIR}/cmake/version.h.in" version.h @ONLY)

if(UNIX AND BUILD_SHARED_LIBS)
  # mkmpi and existing extension tools still open the legacy filename.
  set(kernel_link "libplumedKernel.${SOEXT}")
  set(kernel_target "${plumed_library}")
  if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    string(APPEND kernel_target ".${PROJECT_VERSION}")
  endif()
endif()
set(configurations "${CMAKE_BUILD_TYPE}")
if(CMAKE_CONFIGURATION_TYPES)
  set(configurations ${CMAKE_CONFIGURATION_TYPES})
elseif(NOT configurations)
  set(configurations NOCONFIG)
endif()
list(JOIN plumed_extensions "|" plumed_extension_pattern)
foreach(config IN LISTS configurations)
  set(prefix "${PROJECT_BINARY_DIR}")
  if(CMAKE_CONFIGURATION_TYPES)
    string(APPEND prefix "/${config}")
  endif()
  set(resource "${prefix}/${resource_dir}")
  set(output "${CMAKE_CURRENT_BINARY_DIR}/${config}")
  string(TOUPPER "${config}" upper)
  set(plumed_flags
      "${CMAKE_CXX_FLAGS} ${CMAKE_CXX_FLAGS_${upper}} ${plumed_openmp_flags} ${plumed_torch_flags} -fPIC -std=c++${plugin_standard}"
  )
  foreach(directory IN LISTS MPI_C_INCLUDE_DIRS)
    if(PLUMED_ENABLE_MPI)
      string(APPEND plumed_flags " -I\"${directory}\"")
    endif()
  endforeach()
  string(REPLACE "'" "'\"'\"'" plumed_shell_flags "${plumed_flags}")
  set(plumed_build_options
      "CXX=${CMAKE_CXX_COMPILER}\nCXXFLAGS=${plumed_flags}\nCPPFLAGS=${plumed_cppflags}\nDYNAMIC_LIBS=${plumed_numeric_flags}\n"
  )
  string(REPLACE "\n" "\nmakefile_conf " plumed_config_options
                 "${plumed_build_options}")
  string(REGEX REPLACE "makefile_conf $" "" plumed_config_options
                       "makefile_conf ${plumed_config_options}")
  string(
    SHA256
      plumed_build_id
      "${abi};${BUILD_SHARED_LIBS};${plumed_flags};${CMAKE_MSVC_RUNTIME_LIBRARY}"
  )
  configure_file(config/Config.inc.in "${output}/Config.inc" @ONLY)
  configure_file("${PROJECT_SOURCE_DIR}/cmake/ModuleBuild.inc.in"
                 "${output}/ModuleBuild.inc" @ONLY)
  plumed_bytes("${output}/Makefile.conf.xxd" "${plumed_build_options}")
  configure_file("${PROJECT_SOURCE_DIR}/cmake/config.txt.in"
                 "${resource}/src/config/config.txt" @ONLY)
  if(kernel_link)
    file(CREATE_LINK "${kernel_target}"
         "${prefix}/${CMAKE_INSTALL_LIBDIR}/${kernel_link}" SYMBOLIC)
  endif()
  file(CONFIGURE OUTPUT "${resource}/src/config/module-build-id" CONTENT
       "${plumed_build_id}\n")
  if(UNIX)
    configure_file("${PROJECT_SOURCE_DIR}/cmake/compile-options.sh.in"
                   "${resource}/src/config/compile_options.sh" @ONLY)
  endif()
  foreach(module IN LISTS plumed_modules)
    set(record "${resource}/plugins/${module}.plumed")
    if(module IN_LIST plumed_extensions)
      set(plumed_extension_file
          "${CMAKE_SHARED_LIBRARY_PREFIX}plumed-ext-${module}${CMAKE_SHARED_LIBRARY_SUFFIX}"
      )
      set(extension_use ${plumed_${module}_use})
      list(FILTER extension_use INCLUDE REGEX "^(${plumed_extension_pattern})$")
      list(JOIN extension_use " " plumed_extension_use)
      execute_process(
        COMMAND
          "${Python3_EXECUTABLE}" -B -c
          "from symbols import module_identity
from features import dependency_identity, feature_identity
import sys
name, build, deps, *features = sys.argv[1:]
print(module_identity(name, build) + dependency_identity(name, deps.split()) + feature_identity(name, features))"
          "${module}" "${plumed_build_id}" "${plumed_extension_use}"
          ${plumed_${module}_requires}
        WORKING_DIRECTORY "${PROJECT_SOURCE_DIR}/extensions"
        OUTPUT_VARIABLE identity COMMAND_ERROR_IS_FATAL ANY)
      file(CONFIGURE OUTPUT "${output}/${module}-identity.cpp" CONTENT
           "${identity}" @ONLY)
      configure_file("${PROJECT_SOURCE_DIR}/cmake/module.plumed.in" "${record}"
                     @ONLY)
    else()
      file(REMOVE "${record}")
    endif()
  endforeach()
  file(COPY ${scripts} DESTINATION "${resource}/scripts")
  file(COPY "${PROJECT_SOURCE_DIR}/patches" DESTINATION "${resource}")
  file(COPY main/main.cpp DESTINATION "${resource}/src/main")
  file(COPY colvar/Template.cpp DESTINATION "${resource}/src/colvar")
  file(COPY "${PROJECT_SOURCE_DIR}/vim/templates"
            "${PROJECT_SOURCE_DIR}/vim/autoload" DESTINATION "${resource}/vim")
endforeach()

install(
  TARGETS plumed
  EXPORT plumed-targets
  FILE_SET HEADERS
  DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/${PROJECT_NAME}")
install(TARGETS plumed-cli ${extensions})
if(kernel_link)
  install(FILES "${plumed_output}/${CMAKE_INSTALL_LIBDIR}/${kernel_link}"
          DESTINATION "${CMAKE_INSTALL_LIBDIR}")
endif()
set(package_dir "${CMAKE_INSTALL_LIBDIR}/cmake/${PROJECT_NAME}")
if(NOT BUILD_SHARED_LIBS AND "ITENSOR" IN_LIST plumed_module_features)
  install(FILES "${PROJECT_SOURCE_DIR}/cmake/FindITensor.cmake"
          DESTINATION "${package_dir}")
endif()
configure_file("${PROJECT_SOURCE_DIR}/cmake/plumed-config.cmake.in"
               plumed-config.cmake @ONLY)
write_basic_package_version_file(
  plumed-config-version.cmake
  VERSION "${PROJECT_VERSION}"
  COMPATIBILITY SameMajorVersion)
install(
  EXPORT plumed-targets
  NAMESPACE PLUMED::
  DESTINATION "${package_dir}")
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/plumed-config.cmake"
              "${CMAKE_CURRENT_BINARY_DIR}/plumed-config-version.cmake"
        DESTINATION "${package_dir}")

install(
  DIRECTORY "${PROJECT_SOURCE_DIR}/patches"
  DESTINATION "${resource_dir}"
  USE_SOURCE_PERMISSIONS)
install(PROGRAMS ${scripts} DESTINATION "${resource_dir}/scripts")
install(FILES main/main.cpp DESTINATION "${resource_dir}/src/main")
install(FILES colvar/Template.cpp DESTINATION "${resource_dir}/src/colvar")
install(DIRECTORY "${PROJECT_SOURCE_DIR}/vim/templates"
                  "${PROJECT_SOURCE_DIR}/vim/autoload"
        DESTINATION "${resource_dir}/vim")
install(FILES "${PROJECT_SOURCE_DIR}/vim/scripts.vim"
        DESTINATION "${resource_dir}/vim")
install(FILES "${PROJECT_SOURCE_DIR}/fortran/plumed.f90"
              "${PROJECT_SOURCE_DIR}/fortran/plumed_f08.f90"
        DESTINATION "${resource_dir}/fortran")
install(FILES "${plumed_output}/${resource_dir}/src/config/config.txt"
              "${plumed_output}/${resource_dir}/src/config/module-build-id"
        DESTINATION "${resource_dir}/src/config")
if(UNIX)
  install(FILES "${plumed_output}/${resource_dir}/src/config/compile_options.sh"
          DESTINATION "${resource_dir}/src/config")
endif()
foreach(module IN LISTS plumed_extensions)
  install(FILES "${plumed_output}/${resource_dir}/plugins/${module}.plumed"
          DESTINATION "${resource_dir}/plugins")
endforeach()

file(RELATIVE_PATH plumed_prefix_from_pkgconfig
     "${CMAKE_INSTALL_FULL_LIBDIR}/pkgconfig" "${CMAKE_INSTALL_PREFIX}")
# Only the bundled Windows Python package looks up the DLL by its old name.
set(plumed_link_name "${PROJECT_NAME}")
if(WIN32 AND PLUMED_PIP_BUNDLE)
  set(plumed_link_name plumedKernel)
  set_target_properties(plumed PROPERTIES OUTPUT_NAME "${plumed_link_name}")
  install(SCRIPT "${PROJECT_SOURCE_DIR}/cmake/wheel.cmake")
endif()
configure_file("${PROJECT_SOURCE_DIR}/cmake/plumed.pc.in" plumed.pc @ONLY)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/plumed.pc"
        DESTINATION "${CMAKE_INSTALL_LIBDIR}/pkgconfig")

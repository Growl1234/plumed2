# The kernel includes these tables directly. Keep them in the build tree.
function(plumed_bytes output text)
  string(HEX "${text}" bytes)
  string(REGEX REPLACE "(..)" "0x\\1,\n" bytes "${bytes}")
  string(REGEX REPLACE ",\n$" "\n" bytes "${bytes}")
  file(CONFIGURE OUTPUT "${output}" CONTENT "@bytes@" @ONLY)
endfunction()

function(plumed_commands name)
  file(STRINGS "core/${name}.cpp" cases
       REGEX "^[ \t]*case[ \t]+cmd_[a-zA-Z0-9_]+:")
  set(enums)
  set(map)
  foreach(line IN LISTS cases)
    string(REGEX MATCH "cmd_([a-zA-Z0-9_]+)" command "${line}")
    list(APPEND enums "${command}")
    list(APPEND map "  {\"${CMAKE_MATCH_1}\",${command}}")
  endforeach()
  list(JOIN enums ",\n" enums)
  list(JOIN map ",\n" map)
  file(CONFIGURE OUTPUT "${name}Enum.inc" CONTENT "@enums@\n" @ONLY)
  file(CONFIGURE OUTPUT "${name}Map.inc" CONTENT "@map@\n" @ONLY)
endfunction()

# Disabled modules are also needed to diagnose unavailable actions. Use the
# same source inventory as the targets, in source order for duplicate names.
function(plumed_catalogue output)
  set(sources ${ARGN})
  list(SORT sources)
  set(registrations "")
  set(descriptions "")
  foreach(source IN LISTS sources)
    get_filename_component(module "${source}" DIRECTORY)
    get_filename_component(module "${module}" NAME)
    file(READ "${source}" text)
    string(
      REGEX
        MATCHALL
        "PLUMED_REGISTER_(ACTION|CLTOOL)[ \t\r\n]*[(][ \t\r\n]*[a-zA-Z0-9_:]+[ \t\r\n]*,[ \t\r\n]*\"[a-zA-Z0-9_-]+\""
        entries
        "${text}")
    foreach(entry IN LISTS entries)
      string(REPLACE "REGISTER_CLTOOL" "REGISTER_COMMAND" entry "${entry}")
      string(REGEX MATCH "REGISTER_([A-Z]+)[^\"]+\"([^\"]+)\"" match "${entry}")
      string(APPEND registrations
             "MODULE_${CMAKE_MATCH_1}(\"${CMAKE_MATCH_2}\", \"${module}\")\n")
    endforeach()

    # makeActionDescriptions only uses C++ files, but the map also includes CUDA.
    if(NOT source MATCHES "[.]cpp$")
      continue()
    endif()

    # Read the first line of each PLUMEDOC block as text. Splitting the
    # whole file into a CMake list breaks on unmatched brackets in comments.
    while(
      text
      MATCHES
      "//[+]PLUMEDOC[ \t]+[^ \t\n]+[ \t]+([^ \t\n]+)[^\n]*\n[ \t\n]*/[*][ \t]*\n([ \t]*\n)*([^\n]+)"
    )
      set(summary "${CMAKE_MATCH_3}")
      set(action "${CMAKE_MATCH_1}")
      string(FIND "${text}" "${CMAKE_MATCH_0}" offset)
      string(LENGTH "${CMAKE_MATCH_0}" length)
      math(EXPR offset "${offset} + ${length}")
      string(SUBSTRING "${text}" ${offset} -1 text)
      if(NOT summary MATCHES "^[ \t]*[*]/")
        string(HEX "${summary}" hex)
        string(REGEX REPLACE "(..)" "\\\\x\\1" summary "${hex}")
        string(APPEND descriptions "  {\"${action}\", \"${summary}\"},\n")
      endif()
    endwhile()
  endforeach()
  file(CONFIGURE OUTPUT "${output}/ModuleMap.inc" CONTENT "@registrations@"
       @ONLY)
  file(CONFIGURE OUTPUT "${output}/ActionDescriptions.inc" CONTENT
       "@descriptions@" @ONLY)
endfunction()

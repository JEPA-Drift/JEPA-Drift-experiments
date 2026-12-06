options(digits = 17, warn = 2)
prefix <- "/home/m53/JEPA-Drift-experiments/external/stream-32-native-r"
official <- file.path(prefix, "lib-official")
stopifnot(identical(normalizePath(.libPaths(), mustWork = TRUE),
                    c(official, file.path(prefix, "env/lib/R/library"))))
library(sysbreak)
location <- file.path(official, "sysbreak")
stopifnot(as.character(packageVersion("sysbreak")) == "1.1.0",
          normalizePath(find.package("sysbreak"), mustWork = TRUE) == location,
          normalizePath(getNamespaceInfo(asNamespace("sysbreak"), "path"), mustWork = TRUE) == location)

data("data1", package = "sysbreak")
author_table <- read.table("/inputs/data1.dat", header = FALSE)
stopifnot(all(vapply(author_table, is.numeric, logical(1))), !anyNA(author_table))
author_data <- unname(as.matrix(author_table))
package_data <- unname(as.matrix(data1))
storage.mode(author_data) <- "double"
storage.mode(package_data) <- "double"
print(list(package_data_dim = dim(package_data), gauss_data_dim = dim(author_data)))
stopifnot(identical(dim(package_data), c(150L, 5L)),
          identical(dim(author_data), c(150L, 5L)),
          identical(package_data, author_data, num.eq = FALSE))

fits <- list()
warning_count <- 0L
capture_warnings <- function(label, code) {
    withCallingHandlers(code, warning = function(warning) {
        warning_count <<- warning_count + 1L
        dput(list(witness = label, warning = conditionMessage(warning)))
        invokeRestart("muffleWarning")
    })
}
test_that <- function(label, code) {
    stopifnot(is.null(fits[[label]]))
    scope <- new.env(parent = parent.frame())
    before <- warning_count
    capture_warnings(label, eval(substitute(code), envir = scope))
    if (warning_count != before) stop("warning in test: ", label, call. = FALSE)
    fits[[label]] <<- scope$fit
    cat("PASS", label, "\n")
}
expect_equal <- function(object, expected, tolerance = sqrt(.Machine$double.eps),
                         ignore_attr = FALSE) {
    comparison <- all.equal(object, expected, tolerance = tolerance,
                            check.attributes = !ignore_attr)
    if (!isTRUE(comparison)) stop(paste(comparison, collapse = "\n"), call. = FALSE)
}
capture_warnings("source", source("/inputs/test-gauss.R", local = .GlobalEnv))
stopifnot(length(fits) == 2L)
restricted <- fits[["restricted model reproduces GAUSS"]]
unrestricted <- fits[["unrestricted model: one-break test reproduces GAUSS"]]

reference <- readLines("/inputs/mbr-out.out")
compare <- function(label, actual, rows, width) {
    fields <- strsplit(trimws(reference[rows]), "[[:space:]]+")
    stopifnot(all(lengths(fields) >= width))
    expected <- unlist(lapply(fields, tail, n = width), use.names = FALSE)
    stopifnot(all(grepl("^-?[0-9]+[.][0-9]{3}$", expected)))
    observed <- sprintf("%.3f", actual)
    if (!identical(observed, expected)) {
        stop(sprintf("%s: observed [%s], GAUSS [%s]", label,
                     paste(observed, collapse = ", "), paste(expected, collapse = ", ")))
    }
    print(list(witness = label, rows = rows, observed = observed, gauss = expected))
}
interval <- function(fit, level) as.vector(t(confint(fit, level = level)[, c(1L, 3L)]))
compare("unrestricted SupLR one", unrestricted$testing$statistic[[1L]], 32L, 1L)
compare("restricted SupLR two", restricted$testing$statistic[[2L]], 97L, 1L)
compare("restricted breaks", restricted$estimation$breaks, 105L, 2L)
compare("restricted CI 95", interval(restricted, .95), c(108L, 110L), 2L)
compare("restricted CI 90", interval(restricted, .90), c(109L, 111L), 2L)
compare("restricted covariance", as.vector(t(restricted$estimation$covariance[1:2, ])), 120:121, 2L)

print(list(unrestricted_two_break_statistic = unrestricted$testing$statistic[[2L]],
           unrestricted_two_break_partition = unrestricted$estimation$breaks,
           gauss_two_break_statistic = trimws(reference[33L]),
           gauss_two_break_partition = trimws(reference[66L])))
print(lapply(setNames(nm = loadedNamespaces()),
             function(package) normalizePath(find.package(package), mustWork = TRUE)))
stopifnot(warning_count == 0L)

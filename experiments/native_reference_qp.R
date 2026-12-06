named_definitions <- function(lines) {
    code <- as.list(parse(text = lines, keep.source = FALSE))
    names(code) <- vapply(code, function(entry) {
        stopifnot(is.call(entry), identical(entry[[1L]], as.name("<-")), is.symbol(entry[[2L]]))
        as.character(entry[[2L]])
    }, character(1L))
    stopifnot(!anyDuplicated(names(code)))
    code
}

replace_line <- function(lines, previous, replacement, count = 1L) {
    positions <- lines == previous
    if (sum(positions) != count) stop("Unexpected source line count: ", previous)
    lines[positions] <- replacement
    lines
}

build_p1 <- function(robust, build) {
    ns <- loadNamespace("sysbreak")
    stopifnot(as.character(getNamespaceVersion("sysbreak")) == "1.1.0")
    mass_inverse <- body(getExportedValue("MASS", "ginv"))
    cutoff <- quote(Positive <- Xsvd$d > max(tol * Xsvd$d[1L], 0))
    stopifnot(any(vapply(as.list(mass_inverse), identical, logical(1L), cutoff)))
    print(list(mass_cutoff = cutoff))
    source <- readLines(robust)
    original <- named_definitions(source)
    changed <- c("supft", "suprft")
    for (name in changed) {
        pinned <- eval(original[[name]][[3L]], envir = ns)
        installed <- get(name, envir = ns)
        stopifnot(identical(formals(installed), formals(pinned)),
                  identical(deparse(body(installed)), deparse(body(pinned))))
    }

    block <- c(
        "qp_block_action <- function(weight, x, n, bigt) {",
        "  stopifnot(NROW(x) == n * bigt)",
        "  out <- matrix(weight %*% matrix(x, nrow = n), nrow = NROW(x), ncol = NCOL(x))",
        "  if (!is.null(colnames(x))) colnames(out) <- colnames(x)",
        "  out",
        "}"
    )
    updated <- replace_line(source, "  bigsig <- pinv(sqrm(kronecker(diag(bigt), sigma)))",
                            "  weight <- pinv(sqrm(sigma))", 2L)
    updated <- replace_line(updated, "  xbstar <- bigsig %*% pmatx",
                            "  xbstar <- qp_block_action(weight, pmatx, n, bigt)")
    updated <- replace_line(updated, "  xbstar <- bigsig %*% pmatx_r",
                            "  xbstar <- qp_block_action(weight, pmatx_r, n, bigt)")
    updated <- replace_line(updated, "  ubstar <- matrix(as.vector(bigsig %*% res), ncol = n, byrow = TRUE)",
                            "  ubstar <- matrix(as.vector(qp_block_action(weight, res, n, bigt)), ncol = n, byrow = TRUE)", 2L)
    updated <- c(block, "", updated)
    patched <- named_definitions(updated)
    for (name in changed) {
        symbols <- all.names(patched[[name]][[3L]], functions = TRUE, unique = FALSE)
        stopifnot(!any(c("kronecker", "%x%", "bigsig") %in% symbols),
                  sum(symbols == "qp_block_action") == 2L)
    }
    untouched <- setdiff(names(original), changed)
    stopifnot(identical(original[untouched], patched[untouched]))
    writeLines(source, file.path(build, "robust-original.R"))
    writeLines(updated, file.path(build, "robust-p1.R"))

    package <- file.path(build, "sysbreak")
    payload <- file.path(package, "R/p1-robust.R")
    selected <- patched[c("qp_block_action", changed)]
    writeLines(unlist(lapply(selected, deparse, width.cutoff = 500L), use.names = FALSE), payload)
    stopifnot(identical(selected, named_definitions(readLines(payload))))
    loader <- file.path(package, "R/sysbreak")
    lines <- readLines(loader)
    lines <- replace_line(lines, '    lazyLoad(dbbase, ns, filter = function(n) n != ".__NAMESPACE__.")',
                          '    lazyLoad(dbbase, ns, filter = function(n) !(n %in% c(".__NAMESPACE__.", "supft", "suprft")))')
    anchor <- grep("lazyLoad(dbbase, ns, filter =", lines, fixed = TRUE)
    lines <- append(lines, '    sys.source(file.path(dirname(dbbase), "p1-robust.R"), envir = ns, keep.source = FALSE)', after = anchor)
    writeLines(lines, loader)

    description_path <- file.path(package, "DESCRIPTION")
    metadata_path <- file.path(package, "Meta/package.rds")
    removed <- c("Repository", "Packaged", "Date/Publication")
    description <- read.dcf(description_path)
    description <- description[, setdiff(colnames(description), removed), drop = FALSE]
    description[1L, "Version"] <- "1.1.0.9001"
    write.dcf(description, description_path)
    metadata <- readRDS(metadata_path)
    metadata$DESCRIPTION <- metadata$DESCRIPTION[setdiff(names(metadata$DESCRIPTION), removed)]
    metadata$DESCRIPTION[["Version"]] <- "1.1.0.9001"
    saveRDS(metadata, metadata_path)
    writeLines(c("Modified 2026-12-04 under GPL (>= 3).",
                 "QP_SYSBREAK_COMPAT_BLOCKWISE changes supft and suprft in R/robust.R.",
                 "The pinned CRAN package is sysbreak 1.1.0.",
                 "The original source and the P1 patch accompany this private build."),
               file.path(package, "MODIFICATIONS"))
    manifest <- setdiff(list.files(package, all.files = TRUE, recursive = TRUE), "MD5")
    md5 <- tools::md5sum(file.path(package, manifest))
    stopifnot(!anyNA(md5))
    writeLines(paste0(unname(md5), " *", manifest), file.path(package, "MD5"))
}

p2_definitions <- function() {
    c(
        "qp_mc_cv <- function(q, trm, row, t15, t10) {",
        "  if (!is.numeric(q) || !is.numeric(trm) || length(q) != 1L || length(trm) != 1L ||",
        "      !(q %in% 20) || !(trm %in% c(.15, .10)))",
        "    stop(\"QP_MC_CRITICALS_UNSUPPORTED_TUPLE\", call. = FALSE)",
        "  table <- if (trm == .15) t15 else t10",
        "  if (!is.numeric(row) || length(row) != 1L || !(row %in% seq_len(nrow(table))))",
        "    stop(\"QP_MC_CRITICALS_UNSUPPORTED_TUPLE\", call. = FALSE)",
        "  table[row, ]",
        "}",
        "cvlr <- function(k, q, trm) {",
        "  qp_mc_cv(q, trm, k, s32n_t15_cvlr, s32n_t10_cvlr)",
        "}",
        "cvwd <- function(q, trm, M) {",
        "  if (!is.numeric(M) || length(M) != 1L || !(M %in% 5))",
        "    stop(\"QP_MC_CRITICALS_UNSUPPORTED_TUPLE\", call. = FALSE)",
        "  qp_mc_cv(q, trm, 1L, s32n_t15_cvwd, s32n_t10_cvwd)",
        "}",
        "supseq <- function(l, q, trm) {",
        "  qp_mc_cv(q, trm, l, s32n_t15_supseq, s32n_t10_supseq)",
        "}"
    )
}

assemble_p2 <- function(package, components, definitions, literals, p1) {
    for (component in components) {
        if (component == "p1") {
            stopifnot(file.copy(p1, file.path(package, "R/p1-robust.R")))
        } else {
            stopifnot(file.copy(literals, file.path(package, "R/p2-criticals.R")))
            writeLines(definitions, file.path(package, "R/p2-tests.R"))
        }
    }
    combined <- "p1" %in% components
    skipped <- c(".__NAMESPACE__.", if (combined) c("supft", "suprft"), "cvlr", "cvwd", "supseq")
    skipped <- paste(sprintf('"%s"', skipped), collapse = ", ")
    loader <- file.path(package, "R/sysbreak")
    lines <- replace_line(readLines(loader),
                          '    lazyLoad(dbbase, ns, filter = function(n) n != ".__NAMESPACE__.")',
                          sprintf("    lazyLoad(dbbase, ns, filter = function(n) !(n %%in%% c(%s)))", skipped))
    overlays <- c(if (combined) "p1-robust.R", "p2-criticals.R", "p2-tests.R")
    lines <- append(lines, sprintf('    sys.source(file.path(dirname(dbbase), "%s"), envir = ns, keep.source = FALSE)',
                                   overlays), after = grep("lazyLoad(dbbase, ns, filter =", lines, fixed = TRUE))
    writeLines(lines, loader)

    version <- if (combined) "1.1.0.9003" else "1.1.0.9002"
    description_path <- file.path(package, "DESCRIPTION")
    metadata_path <- file.path(package, "Meta/package.rds")
    removed <- c("Repository", "Packaged", "Date/Publication")
    description <- read.dcf(description_path)
    description <- description[, setdiff(colnames(description), removed), drop = FALSE]
    description[1L, "Version"] <- version
    write.dcf(description, description_path)
    metadata <- readRDS(metadata_path)
    metadata$DESCRIPTION <- metadata$DESCRIPTION[setdiff(names(metadata$DESCRIPTION), removed)]
    metadata$DESCRIPTION[["Version"]] <- version
    saveRDS(metadata, metadata_path)
    writeLines(c("Modified 2026-12-05 under GPL (>= 3).",
                 if (combined) "P1 changes supft and suprft in R/robust.R (2026-12-04).",
                 "P2 changes cvlr, cvwd and supseq in R/tests.R to use sealed MC criticals.",
                 "The pinned CRAN package is sysbreak 1.1.0.",
                 "The original source and applicable patches accompany this private build."),
               file.path(package, "MODIFICATIONS"))
    manifest <- setdiff(list.files(package, all.files = TRUE, recursive = TRUE), "MD5")
    md5 <- tools::md5sum(file.path(package, manifest))
    stopifnot(!anyNA(md5))
    writeLines(paste0(unname(md5), " *", manifest), file.path(package, "MD5"))
}

build_p2 <- function(build, inputs) {
    ns <- loadNamespace("sysbreak")
    stopifnot(as.character(getNamespaceVersion(ns)) == "1.1.0")
    source <- readLines(file.path(inputs, "tests-original.R"))
    original <- named_definitions(source)
    definitions <- p2_definitions()
    updated <- named_definitions(definitions)
    changed <- c("cvlr", "cvwd", "supseq")
    positions <- setNames(attr(parse(text = source, keep.source = TRUE), "srcref"), names(original))
    for (name in rev(names(original)[names(original) %in% changed])) {
        pinned <- eval(original[[name]][[3L]], envir = ns)
        installed <- get(name, envir = ns, inherits = FALSE)
        replacement <- eval(updated[[name]][[3L]], envir = ns)
        stopifnot(identical(formals(installed), formals(pinned)),
                  identical(formals(pinned), formals(replacement)),
                  identical(deparse(body(installed)), deparse(body(pinned))))
        range <- positions[[name]]
        source <- c(head(source, range[[1L]] - 1L), deparse(updated[[name]], width.cutoff = 500L),
                    tail(source, length(source) - range[[3L]]))
    }
    literals <- file.path(inputs, "criticals.R")
    patched <- c(readLines(literals), deparse(updated[["qp_mc_cv"]], width.cutoff = 500L), source)
    untouched <- setdiff(names(original), changed)
    compiled <- named_definitions(patched)
    stopifnot(identical(compiled[untouched], original[untouched]), identical(compiled[changed], updated[changed]))
    writeLines(patched, file.path(build, "tests-p2.R"))
    p1 <- file.path(inputs, "p1-robust.R")
    for (components in list("p2", c("p1", "p2"), c("p2", "p1"))) {
        assemble_p2(file.path(build, paste0(components, collapse = ""), "sysbreak"),
                    components, definitions, literals, p1)
    }
}

attest_p1p2 <- function() {
    ns <- loadNamespace("sysbreak")
    library_path <- Sys.getenv("R_LIBS_USER")
    path <- file.path(library_path, "sysbreak")
    stopifnot(identical(as.character(getNamespaceVersion(ns)), "1.1.0.9003"),
              identical(as.character(packageVersion("sysbreak")), "1.1.0.9003"),
              identical(normalizePath(getNamespaceInfo(ns, "path")), path),
              identical(.libPaths(), c(library_path, .Library)))
    library(sysbreak)
    print(sessionInfo())
    print(list(package_path = path, blas = La_library(), lapack = La_version(), external = extSoftVersion()))
}

qp_read_frame <- function(path) {
    header <- charToRaw('{"dtype":"<f8","order":"C","shape":[941,20]}\n')
    count <- 941L * 20L
    if (!isTRUE(file.info(path)$size == length(header) + count * 8L))
        stop("QP_MC_CRITICALS_UNSUPPORTED_TUPLE", call. = FALSE)
    input <- file(path, "rb")
    on.exit(close(input))
    if (!identical(readBin(input, "raw", n = length(header)), header))
        stop("QP_MC_CRITICALS_UNSUPPORTED_TUPLE", call. = FALSE)
    values <- readBin(input, "double", n = count, size = 8L, endian = "little")
    if (length(values) != count || !all(is.finite(values)) || length(readBin(input, "raw", n = 1L)))
        stop("Invalid QP input values", call. = FALSE)
    matrix(values, nrow = 941L, ncol = 20L, byrow = TRUE)
}

qp_json_string <- function(value) {
    code <- utf8ToInt(enc2utf8(value))
    literal <- code >= 32L & !code %in% c(34L, 92L)
    escaped <- character(length(code))
    escaped[literal] <- intToUtf8(code[literal], multiple = TRUE)
    escaped[!literal] <- sprintf("\\u%04x", code[!literal])
    paste0('"', paste0(escaped, collapse = ""), '"')
}

qp_json <- function(value) {
    if (is.null(value)) return("null")
    if (is.list(value) || length(value) != 1L) {
        items <- vapply(value, qp_json, "")
        if (is.null(names(value))) return(paste0("[", paste(items, collapse = ","), "]"))
        keys <- vapply(names(value), qp_json_string, "")
        return(paste0("{", paste(paste0(keys, ":", items), collapse = ","), "}"))
    }
    if (is.na(value)) return('"NA"')
    if (is.logical(value)) return(if (value) "true" else "false")
    if (is.integer(value)) return(as.character(value))
    if (is.double(value)) return(qp_json_string(sprintf("%a", value)))
    stopifnot(is.character(value))
    qp_json_string(value)
}

qp_active <- function(values) {
    stopifnot(length(values) == 4L, all(is.na(values[-2L])))
    unname(values[[2L]])
}

qp_fit_p1p2 <- function(trim_id, level) {
    if (!trim_id %in% c("T15", "T10") || !identical(level, ".05"))
        stop("QP_MC_CRITICALS_UNSUPPORTED_TUPLE", call. = FALSE)
    frame <- qp_read_frame("/inputs/frame.bin")
    ns <- loadNamespace("sysbreak")
    package <- file.path(Sys.getenv("R_LIBS_USER"), "sysbreak")
    version <- as.character(getNamespaceVersion(ns))
    stopifnot(identical(version, "1.1.0.9003"), identical(normalizePath(getNamespaceInfo(ns, "path")), package))
    trm <- if (trim_id == "T15") .15 else .10
    dat <- as.data.frame(frame)
    names(dat) <- sprintf("z%02d", seq_len(ncol(frame)))
    formula <- as.formula(paste0("cbind(", paste(names(dat), collapse = ","), ") ~ 1"))
    state <- new.env(parent = emptyenv())
    assign("qp_capture", state, envir = .GlobalEnv)
    state$branch <- NULL
    state$seq_l <- NULL
    state$dating <- 0L
    invisible(suppressMessages(trace("unrm", exit = quote(.GlobalEnv$qp_capture$branch <- returnValue()),
                                      where = ns, print = FALSE)))
    invisible(suppressMessages(trace("seqf", tracer = quote(.GlobalEnv$qp_capture$seq_l <- length(br)),
                                      exit = quote(.GlobalEnv$qp_capture$seq_l <- NULL), where = ns, print = FALSE)))
    invisible(suppressMessages(trace("dating_MLE", tracer = quote(.GlobalEnv$qp_capture$dating <- .GlobalEnv$qp_capture$dating + 1L),
                                      where = ns, print = FALSE)))
    condition_record <- function(condition, ordinal) {
        call <- conditionCall(condition)
        name <- if (is.call(call) && is.symbol(call[[1L]])) as.character(call[[1L]]) else ""
        stage <- if (!is.null(state$seq_l)) "SEQ" else if (name == "cvg") "CI" else "FIT"
        list(ordinal = ordinal, class = class(condition)[[1L]], call = name, stage = stage,
             l = state$seq_l, message = conditionMessage(condition))
    }
    conditions <- list()
    fit <- tryCatch(withCallingHandlers(
        sysbreak::sysbreak(formula, data = dat, m = 5L, coef_breaks = "all", trim = trm, brv = FALSE,
                           robust = "hac", prewhit = FALSE, hetq = FALSE, restart = "none",
                           test_level = .05, ci_level = .95, verbose = FALSE),
        warning = function(warning) {
            i <- length(conditions) + 1L
            conditions[[i]] <<- condition_record(warning, i)
            invokeRestart("muffleWarning")
        }), error = identity)
    envelope <- list(backend = "P1P2", version = version, critical_set = "MC", error = NULL,
                     conditions = conditions, conditions_complete = TRUE, dating_calls = state$dating)
    if (inherits(fit, "error")) {
        envelope$error <- condition_record(fit, length(conditions) + 1L)
        return(envelope)
    }

    spec <- fit$spec
    branch <- state$branch
    tests <- branch$testing
    stopifnot(identical(unname(fit$y), frame, num.eq = FALSE), identical(spec$y_names, names(dat)),
              identical(as.integer(spec$y_rows), seq_len(nrow(frame))), isTRUE(spec$brbeta), !spec$restricted,
              state$dating >= 5L, tests$changing_parameters == 20L, length(tests$statistic) == 5L,
              identical(dim(tests$critical_values), c(5L, 4L)), length(tests$sequential) == 4L)
    opts <- spec[c("n", "q", "bigt", "m", "trim", "robust", "brv", "prewhit", "hetq", "test_level", "ci_level")]
    opts <- c(opts, list(y_names = as.list(spec$y_names), y_rows = as.list(as.integer(spec$y_rows)),
                         h = as.integer(round(spec$trim * spec$bigt)), coef_breaks = "all", restart = "none",
                         verbose = FALSE, cv_columns = 4L, cv_active_column = 2L))
    supf <- lapply(1:5, function(k) list(k = k, stat = tests$statistic[[k]], cv = qp_active(tests$critical_values[k, ])))
    seqs <- lapply(tests$sequential, function(step) list(l = as.integer(step$l), stat = step$statistic,
                                                       cv = qp_active(step$critical_values)))
    selected <- fit$br_selected[c("breaks", "wdmax", "wdmax_cv", "wdmax_sig", "level", "m", "sequential")]
    selected$sequential <- lapply(selected$sequential, function(step) list(l = as.integer(step$l),
                                                                            stat = step$statistic, cv = step$cv,
                                                                            sig = step$sig))
    estimation <- NULL
    if (!is.null(fit$estimation)) {
        ci <- fit$estimation$ci_breaks
        estimation <- list(breaks = as.list(as.integer(fit$estimation$breaks)),
                           ci = if (!is.null(ci)) lapply(seq_len(nrow(ci)), function(i) {
                               list(lower = as.double(ci[i, 1L]), upper = as.double(ci[i, 2L]))
                           }))
    }
    c(envelope, list(spec = opts, breaks_by_m = lapply(branch$breaks_by_m, function(p) as.list(as.integer(p))),
                     supf = supf, wdmax = list(stat = qp_active(tests$wdmax), cv = qp_active(tests$wdmax_critical_values)),
                     seq_tests = seqs, br_selected = selected, estimation = estimation))
}

args <- commandArgs(trailingOnly = TRUE)
if (length(args) == 3L && identical(args[[1L]], "build-p1")) {
    build_p1(args[[2L]], args[[3L]])
} else if (length(args) == 2L && identical(args[[1L]], "build-p2")) {
    build_p2(args[[2L]], "/inputs")
} else if (identical(args, "attest-p1p2")) {
    attest_p1p2()
} else if (length(args) == 3L && identical(args[[1L]], "fit-p1p2")) {
    cat(qp_json(qp_fit_p1p2(args[[2L]], args[[3L]])), "\n", sep = "")
} else {
    stop("Invalid QP package operation.", call. = FALSE)
}

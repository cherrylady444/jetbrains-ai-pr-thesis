#!/usr/bin/env Rscript

# Estimate the PR merge-latency model in R.
#
# Normal run from project root:
#   Rscript 25_26/combined_results/regression/merge_latency_model.R
#
# Expected location of this script:
#   25_26/combined_results/regression/merge_latency_model.R
#
# It automatically reads:
#   25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv
#
# It automatically writes:
#   25_26/combined_results/data_all_repos/merge_latency_analysis_dataset_r.csv
#   25_26/combined_results/data_all_repos/merge_latency_model_results_r.txt
#   25_26/combined_results/data_all_repos/merge_latency_model_results_r.coef_table.csv
#   25_26/combined_results/data_all_repos/merge_latency_model_results_r.repo_balance.csv
#   25_26/combined_results/data_all_repos/merge_latency_model_results_r.descriptives_by_ai.csv
#
# Required packages:
#   install.packages(c("sandwich", "lmtest"))
#
# Optional longer contributor-experience history:
#   EXPERIENCE_HISTORY_CSV=25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2024_2026_enriched.csv \
#     Rscript 25_26/combined_results/regression/merge_latency_model.R

options(stringsAsFactors = FALSE)

required_packages <- c("sandwich", "lmtest")
missing_packages <- required_packages[!vapply(required_packages, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing_packages) > 0) {
  stop(
    paste0(
      "Missing required R package(s): ", paste(missing_packages, collapse = ", "),
      "\nInstall them with:\n",
      "  install.packages(c(\"sandwich\", \"lmtest\"))\n"
    ),
    call. = FALSE
  )
}

TARGET_REPOS <- c(
  "ideavim",
  "ktor",
  "koog",
  "ring-ui",
  "Exposed",
  "kotlin-web-site",
  "kotlinconf-app",
  "kotlin",
  "xodus-dnq"
)

required_base_columns <- c(
  "repo",
  "pr_number",
  "author",
  "created_at",
  "merged_at",
  "ai_pr_author",
  "ai_commit_level"
)

required_enriched_columns <- c(
  "additions",
  "deletions",
  "num_commits"
)

get_script_path <- function() {
  args <- commandArgs(trailingOnly = FALSE)
  file_arg <- "--file="
  idx <- grep(paste0("^", file_arg), args)
  if (length(idx) > 0) {
    return(normalizePath(sub(file_arg, "", args[idx[1]]), mustWork = FALSE))
  }
  return(normalizePath(".", mustWork = FALSE))
}

script_path <- get_script_path()
script_dir <- dirname(script_path)
if (basename(script_dir) == "regression") {
  data_dir <- file.path(dirname(script_dir), "data_all_repos")
} else {
  data_dir <- script_dir
}

input_csv <- file.path(data_dir, "all_repos_ai_assisted_prs_2025_2026_enriched.csv")
analysis_csv <- file.path(data_dir, "merge_latency_analysis_dataset_r.csv")
output_txt <- file.path(data_dir, "merge_latency_model_results_r.txt")
coef_csv <- file.path(data_dir, "merge_latency_model_results_r.coef_table.csv")
repo_balance_csv <- file.path(data_dir, "merge_latency_model_results_r.repo_balance.csv")
descriptives_csv <- file.path(data_dir, "merge_latency_model_results_r.descriptives_by_ai.csv")
experience_history_csv <- Sys.getenv("EXPERIENCE_HISTORY_CSV", unset = "")

validate_columns <- function(df, required, label) {
  missing <- setdiff(required, names(df))
  if (length(missing) > 0) {
    stop(paste0(label, " is missing required columns: ", paste(missing, collapse = ", ")), call. = FALSE)
  }
}

safe_numeric <- function(x) {
  suppressWarnings(as.numeric(x))
}

safe_datetime <- function(x) {
  as.POSIXct(x, tz = "UTC", tryFormats = c(
    "%Y-%m-%dT%H:%M:%OSZ",
    "%Y-%m-%d %H:%M:%OS",
    "%Y-%m-%d %H:%M:%OS %z",
    "%Y-%m-%dT%H:%M:%OS%z"
  ))
}

read_dataset <- function(path) {
  if (!file.exists(path)) {
    stop(paste0("Input file not found: ", path), call. = FALSE)
  }
  read.csv(path, stringsAsFactors = FALSE, check.names = FALSE)
}

compute_contributor_experience <- function(analysis_df, history_path = "") {
  if (!is.na(history_path) && nzchar(history_path)) {
    hist <- read_dataset(history_path)
    validate_columns(hist, c("repo", "author", "created_at", "merged_at"), "Experience history CSV")
    hist$created_at <- safe_datetime(hist$created_at)
    hist$merged_at <- safe_datetime(hist$merged_at)
    hist <- hist[hist$repo %in% TARGET_REPOS, , drop = FALSE]
  } else {
    hist <- analysis_df[, c("repo", "author", "created_at", "merged_at")]
  }

  hist <- hist[!is.na(hist$repo) & !is.na(hist$author) & !is.na(hist$merged_at), , drop = FALSE]

  key_hist <- paste(hist$repo, hist$author, sep = "\r")
  split_times <- split(as.numeric(hist$merged_at), key_hist)
  split_times <- lapply(split_times, sort)

  key_current <- paste(analysis_df$repo, analysis_df$author, sep = "\r")
  created_num <- as.numeric(analysis_df$created_at)

  experience <- integer(nrow(analysis_df))
  for (i in seq_len(nrow(analysis_df))) {
    times <- split_times[[key_current[i]]]
    if (is.null(times) || is.na(created_num[i])) {
      experience[i] <- 0L
    } else {
      # Count previous merged PRs only if merged_at < current created_at.
      experience[i] <- sum(times < created_num[i], na.rm = TRUE)
    }
  }

  experience
}

make_descriptives_by_ai <- function(df) {
  groups <- sort(unique(df$AI))
  out <- data.frame()
  for (g in groups) {
    x <- df[df$AI == g, , drop = FALSE]
    row <- data.frame(
      AI = g,
      n = nrow(x),
      mean_merge_latency_hours = mean(x$merge_latency_hours, na.rm = TRUE),
      median_merge_latency_hours = median(x$merge_latency_hours, na.rm = TRUE),
      mean_patch_size = mean(x$patch_size, na.rm = TRUE),
      median_patch_size = median(x$patch_size, na.rm = TRUE),
      mean_num_commits = mean(x$num_commits, na.rm = TRUE),
      median_num_commits = median(x$num_commits, na.rm = TRUE),
      mean_contributor_experience = mean(x$contributor_experience, na.rm = TRUE),
      median_contributor_experience = median(x$contributor_experience, na.rm = TRUE)
    )
    out <- rbind(out, row)
  }
  out
}

cat("MERGE-LATENCY MODEL IN R\n")
cat("========================\n")
cat("Input: ", input_csv, "\n", sep = "")
cat("Output: ", output_txt, "\n\n", sep = "")

df <- read_dataset(input_csv)
validate_columns(df, required_base_columns, "Input CSV")
validate_columns(df, required_enriched_columns, "Input CSV")

# Coerce types.
df$created_at <- safe_datetime(df$created_at)
df$merged_at <- safe_datetime(df$merged_at)
if ("closed_at" %in% names(df)) df$closed_at <- safe_datetime(df$closed_at)

numeric_cols <- intersect(
  c(
    "ai_pr_author", "ai_commit_level", "ai_assisted",
    "additions", "deletions", "patch_size", "num_commits",
    "changed_files", "comments", "review_comments"
  ),
  names(df)
)
for (col in numeric_cols) {
  df[[col]] <- safe_numeric(df[[col]])
}

# Keep target repositories and merged PRs only.
df <- df[df$repo %in% TARGET_REPOS, , drop = FALSE]
df <- df[!is.na(df$created_at) & !is.na(df$merged_at) & !is.na(df$author) & !is.na(df$repo), , drop = FALSE]

# Outcome.
df$merge_latency_hours <- as.numeric(difftime(df$merged_at, df$created_at, units = "hours"))
df <- df[!is.na(df$merge_latency_hours) & df$merge_latency_hours >= 0, , drop = FALSE]
df$log_merge_latency <- log1p(df$merge_latency_hours)

# Treatment.
df$ai_pr_author[is.na(df$ai_pr_author)] <- 0
df$ai_commit_level[is.na(df$ai_commit_level)] <- 0
df$AI <- as.integer(df$ai_pr_author == 1 | df$ai_commit_level == 1)

# Controls.
if (!("patch_size" %in% names(df)) || all(is.na(df$patch_size))) {
  df$patch_size <- ifelse(is.na(df$additions), 0, df$additions) + ifelse(is.na(df$deletions), 0, df$deletions)
} else {
  missing_patch <- is.na(df$patch_size)
  df$patch_size[missing_patch] <- ifelse(is.na(df$additions[missing_patch]), 0, df$additions[missing_patch]) +
    ifelse(is.na(df$deletions[missing_patch]), 0, df$deletions[missing_patch])
}

df$num_commits[is.na(df$num_commits)] <- 0
df$log_patch_size <- log1p(df$patch_size)
df$log_num_commits <- log1p(df$num_commits)

# Contributor experience.
df$contributor_experience <- compute_contributor_experience(df, experience_history_csv)
df$log_contributor_experience <- log1p(df$contributor_experience)

# Time fixed effects.
df$year_month <- format(df$created_at, "%Y-%m")
df$year <- format(df$created_at, "%Y")
df$created_date <- format(as.Date(df$created_at), "%Y-%m-%d")
df$merged_date <- format(as.Date(df$merged_at), "%Y-%m-%d")

# Keep complete model rows.
model_cols <- c(
  "log_merge_latency", "AI", "log_patch_size", "log_num_commits",
  "log_contributor_experience", "repo", "year_month"
)
model_df <- df[complete.cases(df[, model_cols]), , drop = FALSE]
if (nrow(model_df) == 0) {
  stop("No usable rows remain after dropping missing model variables.", call. = FALSE)
}

# Save analysis dataset before modelling.
dir.create(dirname(analysis_csv), recursive = TRUE, showWarnings = FALSE)
write.csv(df, analysis_csv, row.names = FALSE)

# Main model with repository and year-month fixed effects.
model_formula <- log_merge_latency ~ AI + log_patch_size + log_num_commits +
  log_contributor_experience + factor(repo) + factor(year_month)

fit <- lm(model_formula, data = model_df)
robust_vcov <- sandwich::vcovHC(fit, type = "HC3")
robust_test <- lmtest::coeftest(fit, vcov. = robust_vcov)
robust_ci <- lmtest::coefci(fit, vcov. = robust_vcov, level = 0.95)

coef_table <- data.frame(
  term = rownames(robust_test),
  coef = robust_test[, 1],
  std_err = robust_test[, 2],
  t = robust_test[, 3],
  p_value = robust_test[, 4],
  ci_low = robust_ci[, 1],
  ci_high = robust_ci[, 2],
  row.names = NULL
)
write.csv(coef_table, coef_csv, row.names = FALSE)

ai_row <- coef_table[coef_table$term == "AI", , drop = FALSE]
if (nrow(ai_row) == 1) {
  beta_ai <- ai_row$coef[1]
  pct_effect <- 100 * (exp(beta_ai) - 1)
  pct_low <- 100 * (exp(ai_row$ci_low[1]) - 1)
  pct_high <- 100 * (exp(ai_row$ci_high[1]) - 1)
  p_ai <- ai_row$p_value[1]
} else {
  beta_ai <- NA_real_
  pct_effect <- NA_real_
  pct_low <- NA_real_
  pct_high <- NA_real_
  p_ai <- NA_real_
}

repo_total <- as.data.frame(table(model_df$repo), stringsAsFactors = FALSE)
names(repo_total) <- c("repo", "total")
repo_ai <- aggregate(AI ~ repo, data = model_df, FUN = sum)
names(repo_ai) <- c("repo", "ai")
repo_balance <- merge(repo_total, repo_ai, by = "repo", all.x = TRUE)
repo_balance$ai[is.na(repo_balance$ai)] <- 0
repo_balance$human <- repo_balance$total - repo_balance$ai
repo_balance <- repo_balance[order(-repo_balance$ai, repo_balance$repo), ]
write.csv(repo_balance, repo_balance_csv, row.names = FALSE)

descriptives <- make_descriptives_by_ai(model_df)
write.csv(descriptives, descriptives_csv, row.names = FALSE)

sink(output_txt)
cat("MERGE-LATENCY MODEL - R VERSION\n")
cat("===============================\n\n")
cat("Formula:\n")
cat(deparse(model_formula), sep = "\n")
cat("\n\n")
cat("Rows used: ", format(nrow(model_df), big.mark = ","), "\n", sep = "")
cat("Repositories: ", length(unique(model_df$repo)), "\n", sep = "")
cat("Time FE: year_month\n")
cat("Estimator: lm() with factor(repo) and factor(year_month)\n")
cat("Covariance estimator: HC3 heteroskedasticity-robust SE via sandwich::vcovHC\n")
if (nzchar(experience_history_csv)) {
  cat("Contributor experience history: ", experience_history_csv, "\n", sep = "")
} else {
  cat("Contributor experience history: current enriched 2025-2026 dataset only\n")
}
cat("\nAI coefficient interpretation:\n")
cat(sprintf("  beta_AI = %.6f\n", beta_ai))
cat(sprintf("  Approximate percent effect = %.2f%%\n", pct_effect))
cat(sprintf("  95%% CI in percent terms = [%.2f%%, %.2f%%]\n", pct_low, pct_high))
cat(sprintf("  p-value = %.6f\n", p_ai))
cat("\nAI/human balance by repository:\n")
print(repo_balance, row.names = FALSE)
cat("\nDescriptives by AI status:\n")
print(descriptives, row.names = FALSE)
cat("\nRobust coefficient table:\n")
print(coef_table, row.names = FALSE)
cat("\nBase lm() summary, non-robust standard errors shown here only for diagnostics:\n")
print(summary(fit))
sink()

cat("Saved analysis dataset: ", analysis_csv, "\n", sep = "")
cat("Saved model results: ", output_txt, "\n", sep = "")
cat("Saved coefficient table: ", coef_csv, "\n", sep = "")
cat("Saved repo balance table: ", repo_balance_csv, "\n", sep = "")
cat("Saved descriptives: ", descriptives_csv, "\n", sep = "")

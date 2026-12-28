# Where the feature ideas came from

These features were written for Jan. The projects below gave the ideas; none of their code was copied.
Skills taken from GitHub are different: those are copied text, and each skill folder names its source and licence.

## window_control (31)

Moving, hiding, stacking and remembering windows. Ideas from SmartSystemMenu, PowerToys (FancyZones, Workspaces, Always On Top), komorebi and DisplayFusion-like tools. Nothing here closes work without asking the window itself to close, so an app can still ask about unsaved changes.

`close_others`, `dim_other_windows`, `minimise_others`, `monitors_swap`, `next_window_same_app`, `window_borderless`, `window_click_through`, `window_details`, `window_exact_size`, `window_hide`, `window_off_taskbar`, `window_picture`, `window_place`, `window_rename`, `window_roll_up`, `window_text`, `window_to_back`, `window_to_monitor`, `window_unhide`, `windows_by_monitor`, `windows_cascade`, `windows_layout`, `windows_not_answering`, `windows_on_top`, `windows_rescue`, `windows_restore_all`, `windows_side_by_side`, `workspace_delete`, `workspace_list`, `workspace_open`, `workspace_save`

## filecare (42)

Keeping a disk clean and files safe. Ideas from Czkawka, dupeGuru, BleachBit, kondo, organize, PowerRename, New+, TeraCopy-like verified copying, Everything (a name index), restic and Kopia (backups that store each piece of data once). Things are moved to the recycle bin, never erased, and every bulk move can be undone.

`broken_files`, `checksums_check`, `checksums_make`, `copy_verified`, `dev_junk`, `dev_junk_clean`, `drive_honesty_test`, `duplicate_folders`, `file_index_build`, `file_index_find`, `file_moves_undo`, `file_story`, `files_worked_on`, `folder_changed_since`, `folder_from_template`, `folder_remember`, `folder_split`, `folder_template_save`, `junk_clean`, `junk_report`, `long_paths`, `old_versions`, `rename_by_pattern`, `same_music`, `similar_videos`, `snapshot_check`, `snapshot_compare`, `snapshot_list`, `snapshot_make`, `snapshot_prune`, `snapshot_restore`, `snapshot_versions`, `tar_open`, `tidy_rule_add`, `tidy_rule_remove`, `tidy_rules`, `tidy_rules_run`, `wrong_extensions`, `zip_add`, `zip_compare`, `zip_drop`, `zip_take`

## pdfmore (37)

The rest of the PDF jobs. Ideas from Stirling-PDF, paperless-ngx, OCRmyPDF, pdf-arranger, booklet tools and dangerzone. Pages are drawn with PDFium (the engine inside Chrome). The original is never changed.

`pdf_add_bookmarks`, `pdf_as_long_picture`, `pdf_attach_file`, `pdf_black_out`, `pdf_booklet`, `pdf_compare`, `pdf_files_inside`, `pdf_fix_rotation`, `pdf_flatten`, `pdf_grey`, `pdf_highlight`, `pdf_make_safe`, `pdf_make_searchable`, `pdf_merge_folder`, `pdf_name_it`, `pdf_night_colours`, `pdf_note_add`, `pdf_notes_read`, `pdf_on_letterhead`, `pdf_pages_about`, `pdf_paper_size`, `pdf_remove_blank_pages`, `pdf_repair`, `pdf_safety_check`, `pdf_scan_to_text`, `pdf_scanned_look`, `pdf_signatures`, `pdf_split_at_blanks`, `pdf_split_at_bookmarks`, `pdf_split_at_words`, `pdf_split_spreads`, `pdf_stamp`, `pdf_tables`, `pdf_to_pictures`, `pdf_to_word`, `pdf_trim_margins`, `pdf_without_pictures`

## winclean (29)

Cleaning up and tuning Windows. Ideas from winutil, Win11Debloat, Bulk Crap Uninstaller, ContextMenuManager, Autoruns, PowerToys and O&O-style switches. The switches touch only the owner's own settings (no administrator needed) and each one can be turned back the same way.

`battery_wear`, `boot_times`, `browser_extensions`, `classic_right_click_menu`, `environment_backup`, `menu_speed`, `mouse_acceleration`, `path_cleanup`, `pc_timeline`, `privacy_report`, `privacy_tighten`, `privacy_undo`, `program_uninstall`, `programs_by_size`, `programs_new`, `programs_unused`, `reg_file_explain`, `registry_backup`, `right_click_add`, `right_click_items`, `right_click_remove`, `services_not_windows`, `startup_add`, `startup_remove`, `store_app_remove`, `store_apps`, `tasks_not_windows`, `uninstall_leftovers`, `usb_history`

## webkeep (33)

Saving, following and searching the web on this PC. Ideas from karakeep, Linkwarden, buku, ArchiveBox, monolith, FreshRSS, CommaFeed, changedetection.io and Uptime Kuma. Everything is kept in files on this machine; only the pages asked for are fetched.

`bookmarks_dead`, `bookmarks_repeated`, `bookmarks_to_links`, `browser_bookmarks`, `feed_discover`, `feed_follow`, `feeds_followed`, `feeds_new`, `feeds_opml`, `feeds_search`, `highlight_add`, `highlights_review`, `history_on_day`, `history_search`, `history_top_sites`, `link_delete`, `link_find`, `link_save`, `link_tags`, `links_dead`, `links_export`, `links_to_read`, `page_picture`, `page_pictures`, `page_save_offline`, `page_tables`, `page_to_markdown`, `page_to_pdf`, `site_pages`, `site_unwatch`, `site_watch`, `sites_check`, `sites_report`

## siteaudit (15)

What a website gives away about itself. Ideas from web-check, Wappalyzer-like fingerprinting, testssl and observatory tools. Only public answers are read; nothing is attacked, guessed at or logged into.

`site_blocked_by`, `site_certificate_rules`, `site_cookies`, `site_dnssec`, `site_exposed_files`, `site_full_report`, `site_hosting`, `site_insecure_parts`, `site_look`, `site_past`, `site_security_contact`, `site_subdomains`, `site_tls`, `site_trackers`, `site_weight`

## mediamore (38)

Video, sound, pictures and screen capture: the jobs that were still missing. Ideas from LosslessCut (cutting without re-encoding), ShareX (scrolling capture, timed captures, colour and size measuring), HandBrake, Czkawka's video tools, MusicBrainz Picard, digiKam and Photoview. Originals stay as they are; results are new files.

`join_screenshots`, `media_loud_moments`, `media_quiet_parts`, `media_to_text`, `music_playlist`, `music_set_tags`, `music_tags`, `music_tidy`, `photo_set_details`, `photos_by_place`, `photos_clean_details`, `photos_name_by_date`, `photos_shift_time`, `picture_find`, `picture_to_svg`, `program_icon`, `record_gif`, `record_microphone`, `screen_measure`, `screenshots_timed`, `scrolling_picture`, `video_backwards`, `video_black_parts`, `video_blur_area`, `video_change_container`, `video_chapters`, `video_cut_quick`, `video_frames`, `video_in_corner`, `video_keep_tracks`, `video_loop`, `video_make_subtitles`, `video_side_by_side`, `video_split_every`, `video_timelapse`, `video_to_slides`, `video_tracks`, `video_under_size`

## devmore (44)

Whole developer jobs on a real project. Ideas from thefuck, tldr, hyperfine, tokei, jscpd, knip, depcheck, bandit, gitleaks, semantic-release, lazygit, Bruno/Hurl (saved requests with checks), json-server, act and repomix. Code is only read, never run, except where a description says it runs something.

`api_load_test`, `api_run`, `api_save`, `api_saved`, `catch_requests`, `code_copies`, `code_import_circles`, `code_licences`, `code_never_used`, `code_outline`, `code_rename`, `code_risks`, `code_routes`, `code_settings_used`, `code_todos_by_age`, `code_untested`, `code_unused_css`, `code_unused_packages`, `code_uses`, `command_benchmark`, `command_examples`, `command_fix`, `git_draft_pr`, `git_find_breaker`, `git_fix_last_commit`, `git_guard`, `git_join_commits`, `git_next_version`, `git_second_folder`, `git_undo_commit`, `git_update_fork`, `git_who_knows`, `git_write_changelog`, `har_read`, `json_pick`, `log_patterns`, `openapi_read`, `pretend_api`, `project_how_to_run`, `project_to_one_file`, `sqlite_checkup`, `sqlite_compare`, `sqlite_plan`, `sqlite_to_csv`

## cliptext (19)

The clipboard and typing. Ideas from PowerToys (Advanced Paste, Text Extractor, Quick Accent), espanso, Ditto, CopyQ and Beeftext. During a check nothing touches the owner's real clipboard.

`accents`, `clip_change`, `clip_collect`, `clip_file`, `clip_markdown_to_rich`, `clip_open`, `clip_picture_file`, `clip_picture_to_text`, `clip_plain`, `clip_shelf`, `clip_to_file`, `clip_to_json`, `clip_to_markdown`, `clip_what`, `form_details`, `phrase_save`, `phrase_use`, `phrases_list`, `symbol_find`

## library (16)

Your own documents as a library that can be searched and turned into text. Ideas from markitdown, docling, khoj, AnythingLLM, paperless-ngx, Recoll and Obsidian tools. Search uses BM25, worked out here: no model, nothing leaves the PC, and the index is one small SQLite file.

`ai_chats_import`, `anything_to_markdown`, `book_to_chapters`, `folder_to_markdown`, `glossary_from`, `library_add`, `library_remove`, `library_search`, `library_shelves`, `library_similar`, `notes_repeated`, `paper_file`, `papers_ending`, `papers_find`, `papers_totals`, `split_for_ai`

## pcwatch (18)

Watching the PC and the network. Ideas from btop, procs, sniffnet, Angry IP Scanner, TrafficMonitor, ActivityWatch, Process Lasso-like tools and Sysinternals. Reading is free; stopping or pausing things asks first.

`busy_now`, `device_ports`, `internet_drops`, `internet_quality`, `internet_talkers`, `memory_by_program`, `network_devices`, `pc_comings_and_goings`, `pc_note`, `pc_speed_score`, `pc_trend`, `port_free`, `program_eco`, `program_open_files`, `program_pause`, `program_story`, `program_watch`, `wait_until_done`

## phonelink (4)

Phone to PC and back over the home Wi-Fi, with nothing to install on the phone: it opens a page. Ideas from LocalSend, PairDrop, qrcp and Snapdrop. The address holds a random word, so only someone who sees the code can use it; it answers only on the home network and closes by itself.

`pc_to_phone`, `phone_link_status`, `phone_to_pc`, `text_to_phone`

## lifelog (34)

Records for running a life: vehicle, things, money, time, projects, recipes, body, journal and school work. Ideas from LubeLogger, Homebox, Firefly III, ezBookkeeping, Actual, Kimai, Super Productivity, Vikunja, Mealie, Tandoor, Memos, Monica and Anki-style study tools. Every record stays on this PC.

`account_set`, `board_add`, `board_move`, `board_show`, `checklist`, `class_now`, `class_timetable`, `doubt_keep`, `journal`, `journal_look_back`, `meals_week`, `measure_log`, `measures_compare`, `money_move`, `net_worth`, `paper_done`, `papers_report`, `question_add`, `question_paper`, `recipe_keep`, `recipe_open`, `spending_rule`, `spending_sort`, `thing_put`, `thing_where`, `things_list`, `vehicle_due`, `vehicle_fuel`, `vehicle_report`, `vehicle_service`, `week_in_review`, `work_report`, `work_start`, `work_stop`

"""What a request is about, however it is worded: Hindi and Hinglish words in English, and everyday
wordings tied to the abilities that do them. Used only to pick what the model is offered; free and instant.
"""
from __future__ import annotations

import re

# Hindi word beginnings (either script) | English words the abilities are described with
_WORDS = """
yaad|याद|remind reminder
utha dena|jaga|उठा देना|जगा|remind alarm
kal|कल|tomorrow
aaj|आज|today
parso|परसों|day after tomorrow
subah|सुबह|morning
raat|रात|night
baje|बजे|time
ghant[ae]|घंट|hour
minat|मिनट|minutes
kaam|काम|task todo
suchi|soochi|सूची|लिस्ट|list
jod|जोड़|जोड|add
likh|लिख|write
hata|मिटा|हटा|remove delete
dikha|दिखा|show
bata|बता|tell
batao|matlab|मतलब|meaning
dhund|dhoond|ढूंढ|ढूँढ|खोज|find search
khol|खोल|open
chalu|शुरू|चालू|start
band|बंद|बन्द|close stop off
awaaz|awaz|aawaz|आवाज|आवाज़|volume sound
roshni|रोशनी|चमक|brightness
badha|बढ़ा|बढ़ा|increase up
gaan[ae]|गान|media music song
agl[aie]|अगल|next
pichh?l[aie]|पिछल|last previous
screen|स्क्रीन|screen
screenshot|स्क्रीनशॉट|screenshot capture
kholo|खोलो|open
mausam|मौसम|weather
hawa|pradushan|हवा|प्रदूषण|air quality pollution
barish|baarish|बारिश|rain weather
garmi|thand|गर्मी|ठंड|weather temperature
khabar|खबर|समाचार|ख़बर|news headlines
angrez|अंग्रेज|english translate
anuvaad|अनुवाद|translate
kitn[aie]|कितन|how much
guna|गुना|multiply calculate
pratishat|प्रतिशत|percent calculate
jama|ghata|घटा|calculate
meter|मीटर|metres convert
feet|फीट|फुट|feet convert
kilo|किलो|kg convert
kharch|खर्च|ख़र्च|spent expense
rup[ay]y?[ae]|रुपये|रुपए|रुपय|rupees money
paise|पैस|money
udhaar|udhar|उधार|debt owes
baaki|बाकी|बाक़ी|due left
bijli|बिजली|electricity
bill|बिल|bill
sawal|sawaal|सवाल|question quiz practice
pucho|poocho|पूछ|ask quiz
padhai|padhna|पढ़ाई|पढाई|study
itihas|इतिहास|history
ganit|गणित|maths
hal kar|हल कर|solve equation
saar|सार|summary summarise
chhot|chot|छोट|smaller compress
kaat|काट|cut trim
video|वीडियो|विडियो|video
photo|tasveer|फोटो|फ़ोटो|तस्वीर|photo image
pdf|पीडीएफ|pdf merge
dono|दोनों|merge both
file|फाइल|फ़ाइल|file
folder|फोल्डर|folder
dhima|dheema|धीमा|धीरे|slow
slow|hang|अटक|हैंग|slow
jagah|जगह|disk space
battery|बैटरी|battery
internet|net pe|इंटरनेट|नेट|internet
nahi chal|नहीं चल|not working
laptop|लैपटॉप|pc laptop
computer|कंप्यूटर|कम्प्यूटर|computer pc
timer|टाइमर|timer
email|mail|ईमेल|मेल|email
chutti|छुट्टी|leave application
principal|प्रिंसिपल|principal
lock|लॉक|lock
wapas|vapas|वापस|undo back
copy|कॉपी|clipboard copy
chart|graph|चार्ट|ग्राफ|chart
number|ank|अंक|marks numbers
class|क्लास|कक्षा|class timetable
janamdin|janmdin|जन्मदिन|birthday
meeting|मीटिंग|meeting event calendar
calendar|कैलेंडर|calendar event
reminder|रिमाइंडर|reminder
dawa|dawai|दवा|medicine
khana|खाना|food
nuskha|recipe|रेसिपी|recipe
paani|पानी|water
neend|नींद|sleep
password|पासवर्ड|password
anuvad|translate
tasvir|image
tez|तेज|fast
kaunsi|konsi|कौन|which
sangeet|संगीत|music media
dhoop|धूप|sunny weather
hisaab|hisab|हिसाब|spent expense month
lauta|लौटा|gave back debt owes
bach[aei]|left
baaki|बाकी|pending todo
atak|अटक|slow stuck
prashn|प्रश्न|question quiz
chhata|chata|छाता|umbrella weather
recharge|kitab|रिचार्ज|spent expense
lag[ae]|लगे|cost spent
mil[ae]|मिल|got
aay[ae]|aaya|आए|आया|got marks
udhar lena|dene hai|lene hai|देने हैं|लेने हैं|owes debt
kb|केबी|kb size
dheema|slow
aankd|आंकड़|numbers chart
vigyan|विज्ञान|science
teeno|sab|तीनों|सब|merge all
bajao|बजाओ|music volume
baaqi|bach[aei]|बच[ाेी]|left pending todo
haal|हाल|weather
kaha[n]?|kidhar|कहाँ|कहां|किधर|where find
garam|गरम|गर्म|hot slow
bhar|भर|full disk space
dheere|धीरे|quieter slow
bajao|बजाओ|play music
wai-?fai|वाईफाई|वाई-फाई|वाइफाइ|wifi internet
hafta|hafte|हफ्त|week
mahin[ae]|महीन|month
somvar|mangalvar|budhvar|guruvar|shukravar|shanivar|ravivar|itwar|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|day date
shaam|sham ko|शाम|evening
abhi|अभी|now
jaisa|जैसा|undo back
galti|गलती|mistake undo
liy[ae]|लिए|लिया|took
diy[ae]|दिए|दिया|gave
sandesh|संदेश|मैसेज|message
arzi|अर्जी|application leave
exam|pariksha|परीक्षा|एग्जाम|exam
petrol|chai|kiraya|चाय|पेट्रोल|किराया|spent expense
nikal|निकाल|find solve calculate
kyu[n]?|kyon|क्यों|why
"""
GLOSS = []
for _ln in _WORDS.strip().splitlines():
    *_keys, _en = _ln.split("|")
    GLOSS.append((re.compile("|".join(rf"\b{k}" if k[0] < "\u0900" else k for k in _keys), re.I), _en))
_HINDI = re.compile(r"[\u0900-\u097f]|\b(?:hai|hain|kar|karo|kardo|kya|mera|meri|mere|mujhe|mujhse|maine|ko|ka|ki|ke|pe|se|do|de|dena|lo|gaya|gayi|raha|rahi|chal|kitn[aie]|kaun\w*|wala|wali|kholo|"
                    r"batao|dikhao|lagao|likho|pucho|dhundo|jodo|kaha|kal|aaj|baje|isko|usko|nahi|bhai|yaar|aaye)\b", re.I)

# What somebody is after | the abilities for it. Read against the words above added to the request.
_WANTS = [(re.compile(a, re.I), b.split()) for a, b in (
    (r"\b(?:upload|post|publish|put|daal|dal|share)\w*\b.{0,60}\b(?:reels?|shorts?|video|last one)\b.{0,60}\b(?:insta\w*|youtube|yt)\b|\b(?:insta\w*|youtube|yt)\b.{0,30}\b(?:reels?|shorts?)\b.{0,30}\b(?:upload|post|publish|daal|dal)\w*", "post_reel scheduled_tasks"),
    (r"\bschedul\w*\b.*\b(?:task|job|video|short|reel|post|upload|every|daily)|\bevery (?:day|night|morning|evening|week|mon|tue|wed|thu|fri|sat|sun)|\bdaily\b|\beach (?:day|morning|night)|\broz\b|\b(?:reels?|shorts)\b|telegram|scheduled task", "schedule_task scheduled_tasks change_scheduled_task shorts_settings"),
    (r"\b(?:send|give|share|bhej\w*|forward)\b.{0,80}\b(?:photos?|pictures?|pics?|images?|videos?|clip|trailer|file|pdf|documents?|notes|song|telegram|phone|here)\b", "send_to_telegram find_file save_screenshot"),
    (r"\bremind|\bping me|\balarm|don'?t let me forget|\bwake me|nudge me|tell me (?:in|at|when) \d|in \d+ (?:min|hour)\w* (?:tell|say)", "remind_me ask_me_later reminders"),
    (r"\b(?:what|which|show|any|my|list)\b.*\breminder|reminder.*(?:show|which|list)|anything (?:i )?(?:set|planned|on) ", "reminders list_events coming_up_for_me"),
    (r"\bschedule\b|\bappointment|\bmeeting|\bcalendar|\bdate with|\bbook (?:a|the|me)\b.*\b(?:slot|time|call)", "add_event list_events"),
    (r"what'?s on\b|\bam i (?:free|busy)|\bmy (?:day|week|schedule|plans?|month)\b|(?:today|tomorrow|week).*\b(?:schedule|plan|look like|kya)|kya kya|(?:any|got) plans|शेड्यूल", "list_events coming_up_for_me daily_brief todo_list"),
    (r"\b(?:to.?do|my list|task list|shopping list)\b|note (?:it|this|that) down|i (?:need|have|must|gotta) (?:to )?\w+ .*(?:note|add|list)|task todo", "todo_add todo_list todo_done shopping_list"),
    (r"(?:what|anything).*\b(?:left|pending|remaining|still).*\b(?:do|list|finish)?|karna (?:hai|baaki)|बचे", "todo_list my_priorities_now assignments_left"),
    (r"\b(?:i )?(?:finished|completed|done with|did) (?:the|my|with)\b|\bmark .* done|\btick\b|cross .* off|ho gaya|कर लिया|हो गया|kar liya|khatam", "todo_done assignment_done chore_done"),
    (r"what do you (?:know|remember)|did i (?:tell|say|mention)|do you (?:know|remember)|what(?:'s| is) my\b|about (?:me|myself)\b|mera .* (?:kya|kaun)|अपने बारे", "recall_conversation vault_search jan_remembers about_person where_is"),
    (r"\bopen\b|\bgo to\b|\btake me to\b|\bvisit\b|\bpull up\b|\bstart\b|\blaunch\b", "desktop_command open_url find_file"),
    (r"\b(?:close|shut|quit|exit|get rid of|kill)\b", "close_window close_app"),
    (r"\b(?:loud|quiet|volume|sound|mute|unmute|softer)\w*|(?:can'?t|barely) hear", "volume media"),
    (r"\b(?:bright|dim|darker|brightness)\w*|hurt\w* my eyes", "screen_brightness"),
    (r"\b(?:your|own|jan'?s) (?:own )?(?:code|program)\b|\b(?:improve|fix|upgrade) (?:your|my) ?self\b|\bimprovements?\b", "improve_myself my_improvements"),
    (r"\b(?:song|music|track|playlist|gaan[ae])\b|\bplay\b|\bpause\b|\bresume\b", "media volume"),
    (r"\b(?:my|the|this) screen\b|looking at|\bsee this\b|this (?:error|page|window|message)\b|screen .*(?:what|which|tell|read|kya|क्या)", "see_screen read_screen_text screenshot_explained"),
    (r"\baqi\b|air quality|pollut\w*|\bsmog\b|\bair\b.*(?:today|now|outside|clean|bad|like|how|which)", "air_quality weather"),
    (r"\bweather|\brain|umbrella|how (?:hot|cold|warm)|temperature (?:outside|today)|sunny|jacket", "weather weather_week air_quality"),
    (r"\bnews|headline|happening in the world|current affairs", "news_on news_digest hacker_news web_search"),
    (r"\btranslat|hindi m[ei] |angrez|how (?:do|would) (?:you|i) say|\bin (?:hindi|english|french|spanish|german|tamil|bengali|marathi|urdu|punjabi|japanese|korean|chinese|arabic|sanskrit)\b|what'?s \w+ in \w+|mean(?:s|ing)? in\b", "translate define_word"),
    (r"\b(?:feet|foot|inch\w*|metres?|meters?|cm|km|miles?|kgs?|pounds?|lbs?|grams?|litres?|gallons?|celsius|fahrenheit|acres?|ounces?|\d+\s*[cf])\b", "convert_units"),
    (r"\b(?:spent|spend|paid|cost me|expense|kharch\w*|bought .* for)\b", "log_expense spending_chart spend_from_budget budgets_left"),
    (r"(?:money|spending|expenses?).*(?:go|going|month|week|show|total)|how much .*(?:spen|expense)|month.*expense", "spending_chart spend_from_budget budgets_left bank_statement_summary"),
    (r"\b(?:quiz|test|examine|grill) me|ask me .*question|question.*\b(?:quiz|practice)|practice|mock (?:test|paper)", "quiz_me practice_questions quiz_from_text flashcards"),
    (r"\b(?:data|scrap\w*|extract|all the (?:prices|products|jobs|names|items|listings)|every (?:price|product|job|item|listing)|table|csv|excel)\b.*\b(?:from|off|on|of)\b.*(?:web ?sites?|\bsites?\b|web ?page|https?:|www\.|\w\.(?:com|in|org|net|io|gov|co)\b)|\bscrap(?:e|ing)\b|reverse.?(?:api|engineer)|(?:web ?site|site|https?:\S+|\w\.(?:com|in|org|net|io)\b).*\b(?:data|csv|excel|scrape|ka data|se data)\b", "site_data site_data_again site_data_saved"),
    (r"\b(?:gist|tl;?dr|summar\w+|in short|key points|main points|short me)\b", "summarise read_page read_pdf summarise_document file_summary"),
    (r"\b(?:solve|find [a-z]\b|what(?:'s| is) [a-z] (?:when|if))|\d[a-z]\b.*=|=.*\d[a-z]\b|[a-z]\s*\^\s*\d", "solve_equation solve_quadratic simultaneous_equations"),
    (r"\b(?:slow|lag\w*|hang\w*|stuck|freez\w*|frozen|sluggish|eating (?:my|up)|fan (?:is|so) loud|heating|hot laptop)\b", "what_is_slow memory_hogs cpu_top system_health"),
    (r"\b(?:space|storage|disk|drive|full)\b", "disk_space disk_report storage_hogs home_space junk_report"),
    (r"\bbatter|charging|charge left|last (?:an|another|\d+|two|three) (?:more )?hours?|plug(?:ged)? in", "battery_health battery_now power_status"),
    (r"\b(?:online|wi-?fi|internet|connection|network|offline)\b", "network_check why_no_internet wifi_networks speed_test"),
    (r"(?:join|merge|combine|together|(?:one|a) pdf|both|single).*pdf|\bpdfs?\b.*(?:out of|join|merge|combine|one|both|add|together)", "merge_pdfs"),
    (r"(?:photo|picture|image|pic|jpe?g|png)\w*.*(?:small|under|less|size|shrink|compress|kb|reduce|resize)|(?:small|shrink|compress|reduce|resize)\w* .*(?:photo|picture|image|pic)\b", "image_under_size resize_image image_fit"),
    (r"\b(?:make|create|generate|produce|animate|render|build|bana\w*)\b.*\b(?:videos?|film|movie|animations?|animated|reel|intro|short)\b|\bvideo\b.*\bbana\w*", "make_video"),
    (r"(?:cut|trim|keep|chop|shorten).*(?:clip|video|mp4|movie|seconds)|video.*(?:cut|trim|small|short|keep)", "video_trim video_compress video_cut_quick"),
    (r"pomodoro|(?:study|focus|padhai) .*(?:timer|session|start)|let'?s study|timer .*study", "start_study study_timer stop_study"),
    (r"\b(?:e-?mail|mail|letter|application)\b", "draft_email email_template leave_application"),
    (r"screen ?shot|(?:capture|grab|snap|picture of).*(?:screen|window)", "save_screenshot screenshot screenshot_region"),
    (r"\block\b.*(?:screen|pc|laptop|computer|it)|(?:screen|pc|laptop|computer).*\block\b", "lock_screen"),
    (r"(?:shut ?down|turn(?:ing)? off|switch(?:ing)? off|power off|restart|reboot|close|stop|off).*(?:pc|laptop|computer|system)|(?:pc|laptop|computer).*(?:shut ?down|turn off|\boff\b|restart|reboot)|shut ?down in", "schedule_shutdown"),
    (r"\bundo|\brevert|put .* back|roll ?back|take .* back|where they were", "undo_change file_moves_undo undo_rename"),
    (r"\bow(?:e|es|ed)\b|\blent\b|\bdebt|\bborrowed|gave .* (?:rs|rupees|₹)|baaki|बाकी", "record_debt who_owes_whom"),
    (r"\bbills?\b", "add_bill bills_due pay_bill"),
    (r"\b(?:marks?|scored?|grade|result)\b|\bgot \d+|maths .*\d+|(?:maths|physics|chemistry|biology|english|science|history|geography|hindi|computer).* \d+ .*(?:aaye|mile|मिले|आए)", "record_mark marks_report bar_chart mistake_log"),
    (r"\bclass(?:es)?\b|\bperiod\b|timetable|\bpack\b|school tomorrow", "class_now class_timetable make_timetable"),
    (r"\bcop(?:y|ied)\b|clipboard|\bpasted?\b", "clipboard_history read_clipboard"),
    (r"\b(?:chart|graph|plot|visuali[sz]e)\b", "bar_chart chart_picture spending_chart"),
    (r"\bmedicine|\bpills?\b|\btablets?\b|dawa", "medicines_today add_medicine take_medicine remind_me"),
    (r"\bwater\b.*(?:drank|glass|had|log)|(?:drank|had) .*water", "water_log"),
    (r"\b(?:lost|where did i (?:keep|put)|where(?:'s| is| are) my)\b|where find", "where_is thing_where find_file"),
    (r"\bi (?:kept|put|left) (?:my|the)\b|(?:my|the) .* (?:is|are) (?:in|on|under) the\b", "thing_put remember"),
    (r"\bbirthday", "birthdays_coming add_event save_person"),
    (r"\b(?:warn|shout|nudge|buzz|poke|alert|notify) me|me a (?:shout|nudge|buzz|call)", "remind_me"),
    (r"\b(?:tasks?|pending|outstanding|unfinished)\b|what (?:should|do) i do (?:next|now|first)|left due", "todo_list my_priorities_now assignments_left"),
    (r"\b(?:popup|pop-up|dialog|this (?:box|button|question|thing)|warning)\b", "see_screen read_screen_text"),
    (r"\btemperature|\bhumid|\bstorm|\bforecast", "weather weather_week"),
    (r"what (?:does|do|is) .* mean\b|\bmeaning of|english .*(?:what|kya)|(?:hindi|english) (?:me|mein|में)", "translate define_word"),
    (r"\b(?:practi[sc]e|revise|check if i know|test .*(?:history|maths|science|chapter)|mera test)\b", "quiz_me practice_questions flashcards revision_plan"),
    (r"\b(?:shorter|sum up|boil .* down|condense|brief version)\b", "summarise summarise_document file_summary read_file"),
    (r"[a-z]\s*[+\-]\s*[a-z]\s*=|\b[xy] (?:aur|and) [xy]\b", "simultaneous_equations solve_equation"),
    (r"\b(?:forever|crawling|takes? (?:so |too )?(?:long|ages)|not responding|crash\w*|\bhot\b|overheat\w*)", "what_is_slow memory_hogs cpu_top system_health"),
    (r"(?:which|what|biggest|largest|huge).*\b(?:folder|file)s?\b.*(?:huge|big|large|space)?", "storage_hogs disk_report largest_files find_file"),
    (r"(?:pages?|sites?|nothing|website)\b.*(?:won'?t|not|isn'?t|doesn'?t) (?:load|open)", "network_check why_no_internet check_my_site"),
    (r"\S+\.pdf\b.*\S+\.pdf\b|stitch", "merge_pdfs"),
    (r"(?:photo|picture|image|selfie|signature|\S+\.(?:jpe?g|png|webp)).*(?:big|size|kb|mb|small)|size of \S+\.(?:jpe?g|png|webp)", "image_under_size resize_image image_fit"),
    (r"\b(?:write|reply|message|respond|text)\b.* (?:to|for) |message .*(?:likh|write)", "draft_email email_template leave_application"),
    (r"\b(?:power|switch|turn|shut)(?:ing)? (?:it |down |off)", "schedule_shutdown"),
    (r"\bpaid (?:me|him|her|them) back|return\w* my money|\btook\b.*\d|\bgave\b.*\d|\bmujhse .*\d", "record_debt who_owes_whom"),
    (r"\d+ ?(?:/|out of|on) ?\d+|marks numbers|\baverage\b", "record_mark marks_report"),
    (r"\b(?:visual\w*|pie|bars?|diagram)\b", "chart_picture bar_chart"),
    (r"\b(?:exam|test|submission|deadline|due)\b", "add_event list_events exam_countdown add_assignment assignments_left"),
    (r"\b(?:cold|chilly|freezing|warm|windy|foggy|humid|snow\w*|outside|umbrella)\b", "weather weather_week"),
    (r"\b(?:speakers?|headphones?|earphones?|mic|audio|bajao)\b|music volume", "volume media audio_devices"),
    (r"\bmcqs?\b|rapid fire|\bquestions?\b|\btrivia\b|\bviva\b", "quiz_me practice_questions quiz_from_text"),
    (r"\b(?:ram|cpu|memory|stutter\w*|fps|jitter\w*|choppy|task manager)\b", "memory_hogs what_is_slow cpu_top system_health"),
    (r"\b(?:buffer\w*|signal|connected|router|ping|hotspot|bandwidth|nothing (?:opens|loads))\b", "network_check why_no_internet speed_test wifi_networks"),
    (r"\b(?:jpe?g|png|webp|heic|photo|picture|image|selfie|pic)s?\b.*(?:\d+ ?x ?\d+|\d+ ?kb|light\w*|\bcm\b)|\d+ ?kb\b|kb size", "image_under_size resize_image image_fit"),
    (r"(?:pc|laptop|computer)\b.*\d.*\b(?:band|close|off)", "schedule_shutdown"),
    (r"settle|\bsplit\b|\bowes debt|\b(?:from|papa|mummy|bhaiya|didi|dost)\b.*\d+.*took|से \d+ .*लिए", "record_debt who_owes_whom split_bill"),
    (r"how did i do|\b(?:my )?(?:performance|weakest|strongest|report card|percentage|cgpa|gpa)\b|अंक|नंबर", "marks_report record_mark mistake_log"),
    (r"\bsh+h*\b|\bsilence\b|be quiet", "volume media"),
    (r"\bdegrees\b|sunny|\bfog", "weather weather_week"),
    (r"['\"“]\w+['\"”]? .*meaning|\bsynonym|\bdefin(?:e|ition)", "define_word translate"),
    (r"\bdrill|(?:small|short|quick|set .*) test\b", "quiz_me practice_questions maths_drill"),
    (r"\b(?:gb|tb|make room|can i delete|junk|clean ?up)\b", "disk_space disk_report storage_hogs junk_report"),
    (r"\b(?:the net|mbps)\b", "network_check speed_test why_no_internet"),
    (r"\breverse (?:it|that)|\bmistake undo|(?:restore|recover) (?:my|the)|(?:go|one) (?:back )?(?:one )?step|didn'?t mean", "undo_change file_moves_undo undo_rename"),
    (r"\bss\b|photo .*screen|screen .*photo", "save_screenshot screenshot screenshot_region"),
    (r"(?:has|have)n'?t paid|\bpaid me\b|gave back debt|\d+ .*\bgave\b", "record_debt who_owes_whom"),
    (r"^\d{2,3} in \w+", "record_mark marks_report"),
    (r"\bmoney|\bpaise|\bpaisa", "spending_chart log_expense budgets_left who_owes_whom"),
)]


_MONEY = re.compile(r"(?:₹|\brs\.?|\$)\s*\d|\d\s*(?:rs|rupees?|rupay\w*|bucks|₹)\b|\b(?:for|ka|ki|ke|of|worth)\s+\d{2,6}\b(?!\s*(?:min|hour|day|sec|kb|mb|%|percent|people|x|times|page))"
                    r"|\b\d{2,6}\s+(?:for|ka|ki|ke|on|pe)\s+(?!\d)|रुप", re.I)
_DAY = re.compile(r"\b(?:to(?:day|night|morrow)|yesterday|week(?:end)?s?|month|(?:mon|tues|wednes|thurs|fri|satur|sun)day|morning|evening|afternoon|noon|midnight|o'?clock|half past|quarter (?:past|to)"
                  r"|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
                  r"|\b(?:at|by|around|till|before) \d{1,2}(?:[:.]\d\d)?\b(?!\s*(?:%|kb|mb))|\b\d{1,2}\s*(?:am|pm|baje)\b|\bin \d+ (?:min|hour|day|week)|\bdate\b|\d\s*(?:minute|minat|hour|ghante|मिनट|घंटे)", re.I)
_ASKS = re.compile(r"\?|^(?:what|which|when|where|who|how|why|is|are|am|do|does|did|can|will|any|show|kya|kab|kaun)\b|\b(?:kya|kab|कब|क्या)\b", re.I)
# When nothing above fits: the things most days are made of.
EVERYDAY = "remind_me add_event list_events todo_add todo_list see_screen where_is draft_email read_page translate".split()


def gloss(text: str) -> str:
    """English words for the Hindi ones in a request, or nothing when it is plain English."""
    if not _HINDI.search(text):
        return ""
    return " ".join(dict.fromkeys(w for rx, en in GLOSS if rx.search(text) for w in en.split()))


def meaning(text: str) -> tuple[str, list[str]]:
    """(the request with English words for its Hindi ones, abilities that suit it)."""
    whole = text
    if len(text) > 500:                 # a pasted page: what is wanted is said before or after it
        text = text[:300] + " " + text[-200:]
    more = gloss(text)
    full = f"{text} {more}" if more else text
    got = [t for rx, tools in _WANTS if rx.search(full) for t in tools]
    extra = []
    if _DAY.search(full):
        extra += ["list_events", "coming_up_for_me", "add_event"] if _ASKS.search(text) else ["add_event", "remind_me", "todo_add", "list_events"]
    if _MONEY.search(full):
        extra += ["log_expense", "record_debt"]
    if not got and not extra and len(text.split()) > 2:
        extra = EVERYDAY
    # The first abilities of every meaning come before the rest of any one of them.
    heads = [tools[0] for rx, tools in _WANTS if rx.search(full)]
    return (f"{whole} {more}" if more else whole), list(dict.fromkeys(heads + extra + got))


# What only the tools can answer or do: the owner's own things, their PC, and what is live.
_OWN = set("""air_quality remind_me reminders add_event list_events todo_add todo_list todo_done recall_conversation see_screen weather log_expense spending_chart
 what_is_slow memory_hogs disk_space battery_health network_check schedule_shutdown undo_change record_debt add_bill record_mark marks_report class_now clipboard_history
 save_screenshot lock_screen medicines_today water_log where_is thing_put volume media screen_brightness news_on merge_pdfs image_under_size video_trim start_study
 birthdays_coming draft_email close_window""".split())
_PLANS = re.compile(r"(?i)\b(?:my|i|we|am i|kya)\b|मेर|क्या")
_LIVE = {"weather", "news_on", "air_quality"}
_HERE = {"see_screen", "what_is_slow", "memory_hogs", "marks_report"}
# Orders no talk can fill: the thing has to be shown, noted, fetched or pressed.
_ORDER = re.compile(r"(?i)^\W*(?:(?:jan|please|can you|could you|just)\W+)*(?:show|add|put|jot|bring (?:up|back|me)|fire up|get me|take me|hit|enter|block|book|tick|mark|pull up|brief me|chores|things to buy|"
                    r"(?:i )?need to (?:buy|get|call|do)|keep in mind|tap|ask me|read out|tell me what (?:this|that) says)\b"
                    r"|\b(?:chahiye|dikha\w*|chalu kar\w*|likh (?:lo|do)|daal do|bhool\w* mat|le chalo|khol\w*)\b"
                    r"|(?:दिखा|लिखो|लिख लो|डाल दो|जोड़|खोज|पढ़ो|ले चलो|क्लिक|बताना)")
# A plan told in passing: "my cousin's wedding is on 20 february".
_FIXED = re.compile(r"(?i)\b(?:on|next|this|agle|agla)\b.*\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|som\w+|\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*|the \d{1,2}(?:st|nd|rd|th))\b"
                    r"|\b\d{1,2}(?:[:.]\d\d)?\s*(?:am|pm|baje)\b|\bat \d{1,2}[:.]\d\d\b|\d+ (?:dec|jan) to \d+|जाना है|हफ्ते|परसों|\bday date\b")


def needs_hands(text: str, asking_why: bool = False) -> bool:
    """Is this about the owner's things or something live, so that nobody can answer it from the head?"""
    if len(text) > 400:
        return False
    more = gloss(text)
    full = f"{text} {more}" if more else text
    heads = {tools[0] for rx, tools in _WANTS if rx.search(full)}
    if re.match(r"(?i)\W*(?:i feel|i'?m (?:so |feeling )|i am (?:so |feeling ))", text):
        return False
    if asking_why and re.search(r"(?i)\bhow (?:do|can|could|should|to)\b|\bshould i\b|explain (?!the .*(?:open|screen))", text):
        return bool(heads & _LIVE)
    if asking_why and not (re.search(r"(?i)\b(?:my|i|this|here|open|ram|cpu|chrome)\b", text) or more):
        return bool(heads & _LIVE)
    if _ORDER.search(text) or _FIXED.search(full) and not _ASKS.search(text):
        return True
    return bool(heads & (_OWN | _HERE if asking_why else _OWN)) or bool(_DAY.search(full) and _PLANS.search(text) and _ASKS.search(text)) or bool(_MONEY.search(full) and re.search(r"\d", text))


_ROMAN = re.compile(r"(?i)\b(?:hai|hain|hoon|hun|mein|aur|raha|rahi|rahe|rahega|rahegi|nahi|nahin|kar|karo|karna|liye|kya|bhi|thodi|thoda|abhi|aap|aapka|aapke|tumhara|mera|meri|gaya|gayi|diya|bachi|koi|bilkul|kuch|hua|hui|sab|yeh|woh|chal|dekh|sakta|sakte|wala|wali|ko|ka|ki|ke|se|ho)\b")


def in_hindi(text: str) -> bool:
    """Is an answer in Hindi or Hinglish? A quoted word or two does not count."""
    n = len(text.split()) or 1
    return len(re.findall(r"[\u0900-\u097f]+", text)) / n > .3 or len(set(w.lower() for w in _ROMAN.findall(text))) >= 2 and len(_ROMAN.findall(text)) / n > .14


def wants_hindi(text: str) -> bool:
    """Did the owner ask for something written in Hindi (or read back as it stands)?"""
    return bool(re.search(r"(?i)translat|\bin(?:to)? hindi|hindi (?:me|mein|word|line|poem|essay|letter)|hinglish|anuva+d|\bread\b|अनुवाद|हिंदी में|हिन्दी में|पढ़", text))


def spoke_hindi(text: str) -> bool:
    return bool(_HINDI.search(text))

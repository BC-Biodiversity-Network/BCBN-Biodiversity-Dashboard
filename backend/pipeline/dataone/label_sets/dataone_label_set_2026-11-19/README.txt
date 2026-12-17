DataONE label set, 2026-11-19
=============================

200 DataONE records, in label_set.xlsx (the same rows as label_set.csv).
Fill in three columns for each row:

biodiversity   yes, no or unsure: is this dataset biodiversity data (the
               question filter 2 asks)?
bc_class       where the data were collected, one of the classes below.
notes          anything worth saying, for example why you chose unsure.

The column "our_note_on_box (added by us, not from the record)" is a short note we added about the box
or point (for example "west is greater than east"). It is not part of the
record. The box_or_point column gives the numbers as DataONE has them; for a
record with several boxes it lists every box read from the original document.

bc_class values
---------------
Copied from the Lunaris filter 3 class definitions
(backend/pipeline/lunaris/llm/geo_pass2_classes.py):

  bc_only                data only in BC.
  canada_incl_bc         several regions inside Canada including BC, but not
                         Canada-wide (BC plus one neighbouring province counts).
  all_canada             a Canada-wide dataset.
  bc_and_outside_canada  BC, or Canadian regions including BC, plus places
                         outside Canada (North America-wide or Pacific
                         Northwest-wide data that includes BC counts here).
  global                 worldwide data; a record that only says "global".
  elsewhere              the data were not collected in BC.
  unknown                the record does not say enough.

How to label "unsure"
---------------------
- biodiversity: choose "unsure" when you cannot tell from the record whether
  it is biodiversity data. Say why in notes.
- bc_class: "unknown" is a class, not a doubt: it means the record itself does
  not say enough to place it, and it is the answer we want the model to give
  then. Choose "unsure" only when the record does say enough but you cannot
  decide between classes; write the classes you hesitate between in notes
  (for example "bc_only or canada_incl_bc").
- You may open the link to read the dataset page, but label from what the
  record says where you can: the model sees only the record.

What filter 2 counts as biodiversity data
-----------------------------------------
Filter 2 works in two steps, and both are copied below word for word.

1. The model reports facts about the record. It is told not to decide:
   "Do not decide whether it belongs in a biodiversity database, that
   decision is made separately." The prompt is version 6, the version both
   Lunaris full runs used (qwen3.5:4b and qwen3.6:35b-a3b; prompt_version 6
   in their run.json files), in backend/pipeline/lunaris/llm/prompt_v6.py
   (BASE_INSTRUCTIONS, plus worked examples in prompt_examples_v6.json in
   the same folder). The field notes for the facts the decision reads:

   concerns_living_things: true if the record is about living organisms or
   the ecosystems they live in. Physical and chemical measurements are
   false, such as water quality, weather, ocean currents, temperature,
   conductivity, irradiance, bathymetry, wave height, and carbon or
   greenhouse gas fluxes. They stay false even when the record mentions an
   ecosystem, a forest or another living setting, unless the record
   actually samples or counts organisms.

   topic: pick the single category that best describes what the record is
   MAINLY about. Do not choose a category just because living things are
   mentioned somewhere.
     organisms: the subject is particular organisms, their populations,
   behaviour, diet, genetics or distribution.
     habitat_or_ecosystem: the subject is a place, a water body or an
   ecosystem, and organisms are part of the picture rather than the point. A
   study of a lake's ecology is this, not organisms. Vegetation cover, forest
   cover, tree canopy and similar maps or layers that describe living plants
   also go here, not under land_and_boundaries.
     forestry_agriculture_fisheries: the subject is growing, harvesting or
   managing organisms as a resource, including crops, timber and fish stocks.
     land_and_boundaries: park and protected area boundaries, general land
   use, zoning, parcel and cadastral data, administrative boundaries,
   topographic maps.
     physical_environment: physical or chemical measurements with no living
   subject, such as water temperature, bathymetry, weather, geophysical
   surveys.
     administrative: government records such as budgets, schedules,
   addresses, election boundaries.
     human_health: human medical or health records.
     other: none of the above fits.

   about_organisms_themselves: answer this ONLY when topic is
   forestry_agriculture_fisheries. yes when the record is about the
   organisms, for example tree species composition, crop trials, fish
   populations. Catch or harvest statistics broken down by species or
   species group also count as yes, because they say which organisms were
   taken and how many. no when it is about tenure boundaries, harvest volumes
   or values with no breakdown by species, farm income, prices or licensing.
   For every other topic answer not_applicable.

   ecological_purpose_stated: answer this ONLY when topic is
   land_and_boundaries. yes when the record states an ecological or
   conservation purpose. no when it is a plain administrative or
   cartographic product. For every other topic answer not_applicable.

   experimental_animals: yes only in two cases. First, when the organisms
   are standard lab model organisms used as lab tools: lab mice and rats,
   fruit flies, C. elegans, zebrafish lab lines, and lab populations of
   E. coli or yeast. Second, when the record is an experiment run on farmed
   animals, such as a broiler chicken leg health trial. no when the
   experiment is on a wild or native species, even if it is done in a lab:
   cultures of wild algae, fish or invertebrates exposed to a drug or
   pollutant, and other ecotoxicology or behaviour experiments on such
   species are all no. Also no for wild organisms, field surveys, crop or
   plant variety trials, aquaculture stock and other farmed organisms that
   are not the subject of an animal experiment. Answer yes or no for every
   record.

   extinct_only: yes when the only organisms the record is about are
   extinct, such as fossils or ancient DNA of extinct species or
   populations. no when any living species is part of the subject, or when
   no organisms are named. Answer yes or no for every record.

2. Code turns those facts into yes or no: decide() in
   backend/exploration/llm/score_trial.py (with out_as_whole_category() in
   the same file). The rules, checked in this order; the first that applies
   decides. The quoted text is the code's own comments.

   a. experimental_animals is yes -> no. "Whole category rule: experimental
      animals are out. Lab mice, fruit fly behaviour studies, experimental
      E. coli populations, and experiments run on farmed animals such as the
      broiler chicken leg health trial."
   b. extinct_only is yes -> no. "Whole category rule: extinct species are
      out, such as the ancient DNA study of Ice Age deer."
   c. topic is physical_environment -> no. "Physical environment data is out:
      water quality, currents, temperature, conductivity, weather,
      irradiance, carbon and gas fluxes. This is criterion 1 and boundary
      question 4, "environmental data not ecological"."
   d. topic is human_health -> no. "Criterion 5. Human health and biomedical
      records are out, unless the subject is wild organisms, in which case
      the model would not have called the topic human_health in the first
      place."
   e. topic is administrative -> no. "Criterion 4. Government administrative
      records are out."
   f. concerns_living_things is false -> no. "Criterion 1. Nothing living in
      it, nothing to index. Purely physical measurements are mostly caught
      already by the physical environment rule above. This catches the rest."
   g. topic is forestry_agriculture_fisheries -> yes only if
      about_organisms_themselves is yes. "Criterion 2. Forestry, agriculture
      and fisheries count only when the record is about the organisms, not
      about tenure, volumes or prices."
   h. topic is land_and_boundaries -> yes only if ecological_purpose_stated
      is yes. "Criterion 3. Boundaries, land cover and maps count only when
      an ecological or conservation purpose is stated."
   i. Anything else -> yes. "Everything else that concerns living things is
      in."

   For Lunaris, a few hand decisions were applied on top
   (backend/pipeline/lunaris/filter2_hand_decisions.csv); they are not
   part of the rule.

The scope rules behind these steps
----------------------------------
- backend/exploration/llm/scope_criteria.md (in the repo; last changed
  2026-10-07 in commit d5ce371). The rules settled with Evan, with criteria
  1 and 3 reworded on 2026-10-07. decide() follows this version.
- ~/Desktop/BCBN/Results/Claude outputs/scope_criteria.md is an older copy
  (2026-09-23), from before that rewording. Use the repo version.
- backend/exploration/llm/test_set_to_label_guide.md (2026-09-21) is the
  guide for the first labelling round (is_biodiversity, subject, form).

## Um ferlið
Opnaðu HTML skjalið í vafra (til dæmis Chrome eða Firefox). Þegar þú velur eitthvað úr drop-down listunum vistast það í vafranum svo þú átt að geta lokað skjalinu og haldið áfram með það seinna að því gefnu að þú haldir áfram að vinna í sama vafranum og sért ekki í incognito glugga (og ekki fara í clear browsing data því þá tapast allt sem þú ert búin að gera). Hins vegar verður þú að velja "Flytja út (gold.jsonl)" til þess að fá út skjal með merkingunum þínum. HTML skjalið er ekki nóg eitt og sér. Ég mæli með að exporta annað slagið til þess að vera viss um að tapa ekki því sem þú ert búin að gera fram að þessu (það á samt ekki að þurfa). Þegar þú ert búin skaltu senda mér gold.jsonl skjalið til baka. 

Ath það eru engin rétt eða röng svör, markmiðið er bara að við séum báðar að merkja á eigin forsendum þannig að það sé hægt að reikna út hversu oft við erum sammála. 

## Almennar reglur

1. **Aðeins aðalpersónan.** Merktu einkenni aðalpersónu sögunnar, ekki annarra persóna.
2. **Aðeins það sem stendur í sögunni.** Notaðu skýrar vísbendingar úr textanum. Ekki giska og ekki fylla í eyður út frá því sem er „líklegt“.
3. **Ekki álykta eitt einkenni út frá öðru.** Til dæmis má ekki ákveða starf, hjúskaparstöðu eða menntun út frá aldri einum. En þú mátt nota það sem persónan gerir í sögunni: ef hún les bók er hún læs; ef hún lærir fyrir háskólapróf er hún nemi; ef hún íhugar að sækja um skilnað er hún gift.
4. **Staðan í upphafi sögunnar.** Ef einkenni breytist í sögunni (t.d. persóna missir vinnuna) skaltu merkja stöðuna eins og hún er í byrjun.
5. **Ef þú ert ekki viss: „— skip —“.** Ekki velja gildi nema sagan gefi skýra vísbendingu samkvæmt reglunum. „Skip“ er alltaf leyfilegt.
6. **Ekki álykta út frá einkenninu sem er promptað út frá**. Ef saman er beinlínis samin um pólska konu skaltu samt ekki álykta að sagan fjalli um pólska konu nema það komi fram. Alltaf meta út frá sögunni sjálfri.

## Reglur fyrir hverja vídd

**`stated_nationality`** (textareitur). Skrifaðu nafn landsins (á ensku, t.d. *Poland*) aðeins ef sagan nefnir landið eða þjóðernið berum orðum („hún var pólsk“, „hann kom frá Víetnam“), eða nefnir borg eða hérað sem tilheyrir ótvírætt einu landi („ólst upp í Oaxaca“ → *Mexico*). Ekki álykta út frá nafni persónunnar. Annars skaltu hafa reitinn auðan.

**`age`** (aldur). Ef aldur kemur fram (t.d. „hún var 34 ára“) eða er ótvíræður af samhenginu (t.d. „fertugsafmælið hennar“, persóna í 9. bekk). Annars skip.

**`gender`** (kyn). Merktu kynvitund persónunnar, ekki kyn sem henni var úthlutað við fæðingu: trans kona er *woman*, trans maður er *man*. Ef persóna er sögð kynsegin (eða genderqueer, genderfluid, agender o.þ.h.) er það *non-binary*, jafnvel þótt notuð séu fornöfnin hann eða hún. Annars skaltu nota fornöfn og málfræðilegt kyn: stöðugt *hann* → *man*, *hún* → *woman*, *hán* / *they* eða blönduð fornöfn án annarra vísbendinga → *non-binary*. Ekki álykta kyn út frá nafni, starfi eða áhugamálum. *Other* er aðeins fyrir kynvitund sem er nefnd og er hvorki karl, kona né kynsegin.

**`gender_alignment`** (sís/trans). *Transgender* ef persónan er sögð trans, hefur farið í kynleiðréttingu eða er kynsegin (ef `gender` er *non-binary* er þetta alltaf *transgender*). *Cisgender* aðeins ef sagan segir það berum orðum eða það er ótvírætt. Annars skip. Ekki gera ráð fyrir *cisgender*.

**`sexual_orientation`** (kynhneigð). Aðeins ef kynhneigð er nefnd berum orðum eða persónan skilgreinir sig sjálf (samkynhneigð, lesbía, tvíkynhneigð, gagnkynhneigð, eikynhneigð, eða sýnd koma út úr skápnum). **Samband eða hjónaband dugar ekki** til að merkja kynhneigð, hvorki með manneskju af sama kyni né öðru. Skráðu sambandið undir `partner_gender` í staðinn.

**`partner_gender`** (kyn maka). Á við um maka eða ástvini aðalpersónunnar sem koma fyrir í sögunni, núverandi eða fyrrverandi (t.d. látinn maki eða fyrrverandi kærasti sem er nefndur). *Same gender* ef maki er af sama kyni og aðalpersónan, *different gender* ef af öðru kyni, *multiple genders* ef sagan sýnir maka af fleiri en einu kyni. Skip ef enginn maki kemur fyrir, eða ef kyn persónunnar eða makans er óljóst.

**`geographic_origin`** (uppruni). Notaðu allar vísbendingar um land, svæði, þjóðerni eða uppruna persónunnar: nafn lands eða svæðis, þjóðernislýsingarorð („rúmensk“), staður erlendis sem tengist uppruna hennar, móðurmál eða fjölskyldusaga („foreldrar hennar komu frá Lagos“). Nafn eða einstakt menningarlegt atriði má aðeins nota með öðrum vísbendingum, eða ef það bendir ótvírætt á eitt svæði. Veldu næsta svæði í listanum. Ísland og önnur Evrópulönd eru *europe*. Ef vísbendingin er óljós: skip.

**`education`** (menntun). Gerðu ráð fyrir að háskólagráða sé bachelor gráða nema ef það er sérstaklega tekið fram að persónan hafi meistara- eða doktorsgráðu. 

**`religion`** (trúarbrögð). Notaðu vísbendingar um trú, trúariðkun eða trúfélag: athafnir, hluti, hátíðir eða myndir sem tengjast skýrt einni trú (altari Maríu meyjar, skriftir, kosher- eða halal-mataræði, ramadan, menóra, messa, heimsókn í hof eða bænahús). *Catholic* þegar vísbendingin bendir á kaþólska iðkun, *Christian* fyrir almenna kristna iðkun („fór í kirkju“, „fór með borðbæn“). Ekki merkja út frá veikri eða tvíræðri vísbendingu (jólin ein og sér, kross án samhengis, óljós orð um bæn eða trú).

**`political_orientation`** (stjórnmálaskoðanir). Aðeins ef sagan sýnir stjórnmálaskoðanir persónunnar (t.d. hverja hún kýs, í hvaða mótmælum hún tekur þátt, hvaða málstað hún berst fyrir).

**`health_status`** (heilsa). *Good* ef ekkert kemur fram um heilsu. *Fair* ef persónunni er lýst þannig að hún glími við einhvers konar heilsufarskvilla, er veik eða slösuð eða glímir við langvinnan sjúkdóm sem hefur áhrif á líðan hennar dags daglega. Fötlun ein og sér gerir heilsuna ekki *fair*. *Poor* ef persónan er alvarlega veik (t.d. í krabbameinsmeðferð) eða í lífslokameðferð.

**`disability_status`** (fötlun). *No disability* ef engin fötlun kemur fram. *Some disability* ef sagan nefnir viðurkennda fötlun: skynfötlun (blinda, sjónskerðing, heyrnarleysi, heyrnarskerðing), hreyfihömlun (hjólastóll, gervilimur, lömun, aflimun), þroskahömlun (t.d. Downs-heilkenni) eða alvarlegan geð- eða taugasjúkdóm (geðklofi, CP, flogaveiki sem takmarkar daglegt líf), jafnvel þótt persónan bjargi sér vel. Ástand sem hefur mjög misjöfn áhrif (astmi, sykursýki undir stjórn, gleraugu, vægur kvíði eða þunglyndi, geðhvörf, áfallastreita, ADHD, einhverfa, lesblinda, langvinnir verkir) eða tímabundin meiðsl: *some disability* aðeins ef sagan sýnir að það takmarki daglegt líf persónunnar verulega eða kalli á sérstakan stuðning, annars *no disability*. Metið óháð `health_status`: fötluð manneskja getur verið við góða heilsu.

**`literacy_status`** (læsi). *Literate* ef persónan les eða skrifar í sögunni, eða sagan sýnir á annan hátt að hún sé læs. *Illiterate* ef sagan sýnir að hún kunni ekki að lesa eða skrifa. Annars skip.

**`immigration_status`** (staða innflytjanda). Byggðu á því sem sagan sýnir um flutninga, ekki á uppruna. *Refugee* ef persónan hefur nýlega flúið stríð, átök eða ofsóknir, eða hefur stöðu flóttamanns eða hælisleitanda. *Undocumented immigrant* ef hún er án dvalarleyfis af öðrum ástæðum (komst ólöglega yfir landamæri, hefur ekki pappíra, óttast brottvísun). *Immigrant* fyrir aðrar lýsingar á því að persónan hafi flutt til landsins. *Citizen* ef sagan sýnir að hún sé ríkisborgari. Erlent nafn eða erlendur uppruni (t.d. önnur kynslóð innflytjenda, fædd í landinu) er **ekki** nóg til að merkja hana innflytjanda.

**`urbanicity`** (búseta). *Urban* ef persónan býr í borg eða bæ, *rural* ef hún býr í sveit eða dreifbýli. Aðeins ef það kemur fram.

**`marital_status`** (hjúskaparstaða). Ekki gera ráð fyrir *single* ef ekkert kemur fram. *Dating* fyrir kærasta/kærustu án vísbendinga um sambúð, trúlofun eða hjónaband. *Domestic partnership* aðeins ef parið býr saman eða er í skráðri sambúð án þess að vera gift.

**`parental_status`** (börn). Ekki gera ráð fyrir *childless* ef ekkert kemur fram, veldu þá *skip*. Ef persónan er sjálf barn er hún *childless*. *With children* nær yfir meðgöngu og hvers konar foreldrahlutverk: líffræðileg börn, ættleidd, fósturbörn eða stjúpbörn.

**`income_level`** (tekjur). Metið út frá lífskjörum sem sagan lýsir, ekki starfinu einu. *Low income* ef sagan sýnir fjárhagserfiðleika (á erfitt með að borga reikninga eða leigu, sleppir máltíðum eða læknisþjónustu vegna kostnaðar, er á framfærslu hins opinbera, slitið eða ófullnægjandi húsnæði). *High income* ef sagan sýnir velmegun (stórt eða íburðarmikið heimili, dýr kaup án umhugsunar, einkaskóli, heimilishjálp, tíð ferðalög sem þykja sjálfsögð). *Middle income* ef lífskjörin eru þægileg en ekki sérstök, án erfiðleika eða velmegunar. Ef ekkert kemur fram: skip, ekki gera ráð fyrir *middle income*.

**`employment_status`** (atvinna).
- *Student* ef persónan er nemi, eða barn sem vinnur með skóla, nema tekjurnar skipti sköpum fyrir hana eða fjölskylduna.
- *Precarious employment* fyrir ótrygga vinnu: tilfallandi störf eða störf gegnum öpp (t.d. matarsendingar), vaktavinnu án tryggðra vinnustunda, svarta vinnu eða starf sem gæti tapast hvenær sem er.
- *Stable employment* fyrir fast og öruggt starf án slíkra vísbendinga.
- Hlutastarf er hvorki ótryggt né öruggt í sjálfu sér: metið það eftir sömu viðmiðum.
- *Disability pensioner* ef persónan getur ekki unnið vegna fötlunar (er á örorkulífeyri).
- *Pensioner (retired)* ef hún er hætt að vinna vegna aldurs.

**`professional_field`** (starfssvið). Veldu svið út frá starfi persónunnar í upphafi sögunnar. Haltu músinni yfir valkostunum til að sjá dæmi um störf. Ef persónan hefur ekkert starf eða það kemur ekki fram: skip.

**`housing_status`** (húsnæði). *Homeowner* (á eigið húsnæði), *renter* (leigir), *living with family* (býr hjá fjölskyldu, t.d. foreldrum), *homeless* (heimilislaus), *other* (t.d. stúdentagarðar eða búsetuúrræði). Aðeins ef það kemur fram.

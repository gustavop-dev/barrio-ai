"""The gallery as the team reads it (galeria_fotos.py): the stored description of each photo, the photos that start a
post and the evidence every later stage reads. No network and no spend: Claude is patched, the image stage runs without
providers, and every test writes its files to a temporary MEDIA_ROOT."""
import json
import os
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from team_backend import editor_visual, editorial, galeria_fotos, guardas, imagenes, infografias, jobs, lider, operador
from team_backend.connectors_images import FakeImageConnector
from team_backend.models import ActionProposal, AuditEvent, Capture, EditorialPiece, GalleryPhoto, Job
from team_backend.tests.test_imagenes import png
from team_backend.tests.test_publicacion import EditorialBase, GOOD_POST, answers

SEEN={'descripcion':'Un portátil abierto sobre la mesa de un café, con una taza al lado y gente al fondo.',
      'alt':'A laptop open on a café table next to a cup of coffee.','lugar':'café','personas':3,'protagonista':'no',
      'objetos':['portátil','taza'],'texto_visible':'','ambiente':'trabajo tranquilo',
      'angulos':['un día de trabajo fuera de la oficina','lo que cambia al trabajar sin reuniones']}
PHOTO_POST='Working from a café today, with a laptop and a coffee, one question kept coming back.\n\n'+GOOD_POST
STAGES=['editorial-director','editorial-redactor','editorial-lectores','editorial-seleccion','editorial-verificador']
BROKEN_JPEG=b'\xff\xd8\xff\xe0'+b'\x00\x10JFIF'+bytes(54)  # passes the upload's sniff, cannot be decoded


def upload(raw=None,name='foto.png',mime='image/png'):
    return SimpleUploadedFile(name,raw or png(),content_type=mime)


class GalleryBase(EditorialBase):
    switches={}

    def setUp(self):
        super().setUp()
        off={'GALLERY_DESCRIBE_ENABLED':'false','GALLERY_PHOTO_IDEAS_ENABLED':'false','GALLERY_DESCRIBE_DAILY':'20','GALLERY_DESCRIBE_MODEL':''}
        env=patch.dict(os.environ,dict(off,**self.switches));env.start();self.addCleanup(env.stop)
        self.described=[]

    def describer(self,answer=None,error=None):
        """The vision model: the same description for every photo, or a provider failure."""
        def fake(system,message,max_tokens=None,output_schema=None,effort=None,purpose='agent-run',model=None,**_):
            self.described.append({'system':system,'message':message,'purpose':purpose,'model':model,'schema':output_schema})
            if error:raise error
            return {'text':json.dumps(answer or SEEN),'model':model,'estimated_usd':0.01}
        return patch('knowledge.providers.claude',side_effect=fake)

    def stored(self,group=None,raw=None,mime='image/png',description=SEEN['descripcion'],alt=SEEN['alt'],**fields):
        """A photo already in the gallery, described unless `description` is empty."""
        raw=raw or png()
        photo=GalleryPhoto(mime=mime,size_bytes=len(raw),created_by=self.gustavo,upload_group=group,description=description,
            description_data={'alt':alt,'place':'café','people':3,'owner':'no','objects':['portátil'],'visible_text':'',
                              'mood':'trabajo tranquilo','angles':['un día de trabajo fuera de la oficina']} if description else {},
            described_at=timezone.now() if description else None,**fields)
        photo.image.save('foto.png',ContentFile(raw),save=False);photo.save()
        return photo

    def send(self,*files):
        response=self.human.post('/api/v1/galeria',{'fotos':list(files)},format='multipart')
        self.assertEqual(response.status_code,201,response.content)
        return response.json()


class SwitchesOffTests(GalleryBase):
    def test_an_upload_queues_nothing_and_no_model_is_asked(self):
        with patch('knowledge.providers.claude',side_effect=AssertionError('No paid call')):
            created=self.send(upload(),upload())
            capture=self.human.post('/api/v1/capturas',{'fotos':[upload()]},format='multipart')
            self.assertEqual(capture.status_code,201,capture.content)
            self.drain()
            self.assertEqual(galeria_fotos.queue(self.autobot),0)
        self.assertFalse(Job.objects.filter(kind='describe_photos').exists())
        # Photos sent together still stay together, and the API says there is nothing to read yet.
        self.assertEqual(len({p['upload_group'] for p in created}),1)
        self.assertEqual([(p['description'],p['description_state'],p['description_angles']) for p in created],[('','sin_descripcion',[])]*2)
        self.assertEqual(GalleryPhoto.objects.exclude(description='').count(),0)

    def test_a_piece_is_prepared_exactly_as_before_even_with_described_photos(self):
        group=uuid.uuid4();self.stored(group);self.stored(group)
        piece=self.plan(answers())
        self.assertEqual(piece.state,'ready')
        self.assertEqual([c[0] for c in self.calls],STAGES)
        director=self.calls[0][1]
        self.assertNotIn('photo_ideas_from_gustavo',director)
        self.assertEqual(len(director['gallery']),2)
        self.assertTrue(all('description' not in photo for photo in director['gallery']))
        for purpose,data,system in self.calls:
            self.assertNotIn('photo_evidence',data,purpose)
            self.assertNotIn('photo_evidence',system,purpose)
            self.assertNotIn('photo_ideas',system,purpose)
        self.assertNotIn('photo_group',piece.brief);self.assertNotIn('photo_evidence',piece.brief)
        self.assertEqual(set(piece.verification['context']),{'public_facts','private_guidance','orientation'})
        self.assertNotIn('photo_evidence',editor_visual.system())
        self.assertEqual(galeria_fotos.photo_ideas(),[])


class DescribeTests(GalleryBase):
    switches={'GALLERY_DESCRIBE_ENABLED':'true'}

    def test_an_upload_queues_one_job_that_describes_each_photo_once(self):
        created=self.send(upload(),upload(png(color='#223344')))
        ids=sorted(p['id'] for p in created)
        self.assertEqual([p['description_state'] for p in created],['pendiente','pendiente'])
        job=Job.objects.get(kind='describe_photos')
        self.assertEqual((job.params,job.execute,job.owner),({'photos':ids},True,self.gustavo))
        with self.describer():self.drain()
        job.refresh_from_db()
        self.assertEqual((job.state,job.result_status),('complete','fotos:2/2'))
        self.assertEqual(len(self.described),2)  # one vision call per photo
        for call in self.described:
            self.assertEqual((call['purpose'],call['model']),('gallery-describe',galeria_fotos.model()))
            self.assertEqual([block['type'] for block in call['message']],['text','image'])
            self.assertEqual(call['message'][1]['source']['media_type'],'image/png')  # the bounded preview, never the original
            self.assertIn('No adivines quién es nadie',call['system'])
            self.assertEqual(call['schema'],galeria_fotos.SCHEMA)
        photos=list(GalleryPhoto.objects.order_by('id'))
        self.assertEqual({p.description for p in photos},{SEEN['descripcion']})
        self.assertEqual(photos[0].description_data,{'alt':SEEN['alt'],'place':'café','people':3,'owner':'no','objects':['portátil','taza'],
                                                     'visible_text':'','mood':'trabajo tranquilo','angles':SEEN['angulos']})
        self.assertTrue(all(p.described_at and p.description_model==galeria_fotos.model() and p.description_provider=='anthropic'
                            and p.description_attempts==1 for p in photos))
        self.assertEqual(AuditEvent.objects.get(action='gallery.described').metadata,{'described':2,'failed':0})
        listed=self.human.get('/api/v1/galeria').json()['results']
        self.assertEqual({(p['description'],p['description_state']) for p in listed},{(SEEN['descripcion'],'descrita')})
        self.assertEqual(listed[0]['description_angles'],SEEN['angulos'])
        self.assertIsNotNone(listed[0]['described_at'])
        # Described once: neither the same job again nor the daily catch-up pays for them a second time.
        with patch('knowledge.providers.claude',side_effect=AssertionError('Already described')):
            self.assertEqual(galeria_fotos.run(self.gustavo,{'photos':ids}),{'described':0,'failed':0})
            self.assertEqual(galeria_fotos.queue(self.autobot),0)

    def test_a_capture_s_photos_are_described_and_grouped_by_their_capture(self):
        body=self.human.post('/api/v1/capturas',{'fotos':[upload(),upload()]},format='multipart')
        self.assertEqual(body.status_code,201,body.content)
        self.assertEqual(sorted(Job.objects.values_list('kind',flat=True)),['describe_photos','process_capture'])
        with self.describer():self.drain()
        capture=Capture.objects.get()
        self.assertEqual(capture.outcome['text'],'Está en tu Galería')  # photos alone still go to the gallery unasked
        self.assertEqual(len(self.described),2)
        self.assertEqual({(p.upload_group,p.description) for p in GalleryPhoto.objects.all()},{(capture.id,SEEN['descripcion'])})

    def test_profile_photos_are_never_described(self):
        from team_backend import capturas
        photo=self.stored(description='',category='perfil')
        self.assertFalse(galeria_fotos.queue_upload(self.gustavo,[photo]))
        self.assertEqual(galeria_fotos.queue(self.autobot),0)
        self.assertFalse(Job.objects.filter(kind='describe_photos').exists())
        self.assertEqual(capturas.photo_payload(photo)['description_state'],'sin_descripcion')
        with patch('knowledge.providers.claude',side_effect=AssertionError('Never a profile photo')) as model:
            self.assertEqual(galeria_fotos.run(self.gustavo,{'photos':[str(photo.id)]}),{'described':0,'failed':0})
        model.assert_not_called()

    def test_a_photo_that_fails_stays_usable_and_is_tried_a_limited_number_of_times(self):
        broken=self.send(upload(BROKEN_JPEG,'foto.jpg','image/jpeg'))[0]
        with patch('knowledge.providers.claude',side_effect=AssertionError('Nothing to send')):self.drain()
        job=Job.objects.get(kind='describe_photos')
        self.assertEqual((job.state,job.result_status),('complete','fotos:0/1'))  # the job does not fail: the photo waits
        good=self.stored(description='')
        now=timezone.now()
        for day in range(1,4):
            with self.describer(error=ValueError('Proveedor no disponible')):
                self.assertEqual(galeria_fotos.queue(self.autobot,now+timedelta(days=day)),1 if galeria_fotos.pending().exists() else 0)
                self.drain()
        photos={str(p.id):p for p in GalleryPhoto.objects.all()}
        self.assertEqual((photos[broken['id']].description_attempts,photos[str(good.id)].description_attempts),(3,3))
        self.assertEqual(len(self.described),3)  # only the decodable photo ever reached the provider
        self.assertFalse(galeria_fotos.pending().exists())
        self.assertEqual(galeria_fotos.queue(self.autobot,now+timedelta(days=5)),0)  # nothing left to try
        listed={p['id']:p for p in self.human.get('/api/v1/galeria').json()['results']}
        self.assertEqual({p['description_state'] for p in listed.values()},{'sin_descripcion'})
        self.assertEqual({p['state'] for p in listed.values()},{'sin_usar'})  # still in the gallery, still usable
        self.assertEqual(len(imagenes.candidates()),2)

    def test_the_daily_catch_up_describes_older_photos_once_a_day_within_its_cap(self):
        for _ in range(3):self.stored(description='')
        self.stored(description='',category='perfil')
        now=timezone.now()
        with patch.dict(os.environ,{'GALLERY_DESCRIBE_DAILY':'2'}),self.describer():
            self.assertEqual(galeria_fotos.queue(self.autobot,now),1)
            self.assertEqual(galeria_fotos.queue(self.autobot,now),0)  # one catch-up a day
            self.drain()
            self.assertEqual(GalleryPhoto.objects.exclude(description='').count(),2)
            self.assertEqual(galeria_fotos.queue(self.autobot,now),0)
            self.assertEqual(galeria_fotos.queue(self.autobot,now+timedelta(days=1)),1)
            self.drain()
        self.assertEqual(len(self.described),3)
        self.assertEqual(list(GalleryPhoto.objects.filter(description='').values_list('category',flat=True)),['perfil'])
        day=now.astimezone(operador.local_tz()).date().isoformat()
        self.assertEqual(Job.objects.filter(kind='describe_photos').order_by('created_at').first().params,{'day':day})

    def test_without_budget_nothing_is_tried_or_counted(self):
        photo=self.stored(description='')
        with patch('team_backend.editorial.budget_left',return_value=0),patch('knowledge.providers.claude',side_effect=AssertionError('No budget')):
            self.assertEqual(galeria_fotos.queue(self.autobot),0)
            self.assertEqual(galeria_fotos.run(self.gustavo,{'photos':[str(photo.id)]}),{'described':0,'failed':0,'skipped':'sin_presupuesto'})
        photo.refresh_from_db()
        self.assertEqual((photo.description,photo.description_attempts),('',0))

    def test_an_answer_is_bounded_and_an_unusable_one_is_a_failure(self):
        long=dict(SEEN,descripcion='x'*5000,alt='y'*900,objetos=['o']*20,angulos=['a','b','c','d'],personas=-4,protagonista='Gustavo')
        description,data=galeria_fotos.parse(json.dumps(long))
        self.assertEqual((len(description),len(data['alt']),len(data['objects']),len(data['angles'])),(900,300,8,3))
        self.assertEqual((data['people'],data['owner']),(None,'no_se'))
        for bad in ('no es json','[]',json.dumps(dict(SEEN,descripcion='  '))):
            with self.assertRaises(ValueError):galeria_fotos.parse(bad)
        photo=self.stored(description='')
        with self.describer(answer=dict(SEEN,descripcion='')):
            self.assertFalse(galeria_fotos.describe(photo))
        photo.refresh_from_db()
        self.assertEqual((photo.description,photo.description_attempts),('',1))


class PhotoIdeasTests(GalleryBase):
    switches={'GALLERY_DESCRIBE_ENABLED':'true','GALLERY_PHOTO_IDEAS_ENABLED':'true'}

    def test_only_described_wordless_unused_recent_groups_are_offered(self):
        ready=uuid.uuid4();first=self.stored(ready);second=self.stored(ready)
        waiting=uuid.uuid4();self.stored(waiting);self.stored(waiting,description='')            # one photo not described yet
        used=uuid.uuid4();self.stored(used);self.stored(used,state='publicada')                  # the group already went out
        old=uuid.uuid4();self.stored(old,created_at=timezone.now()-timedelta(days=20))           # outside the 14 days
        self.stored(None)                                                                        # uploaded before groups existed
        self.stored(uuid.uuid4(),category='perfil')
        heic=uuid.uuid4();self.stored(heic,mime='image/heic')                                    # not publishable by IMG
        idea=Capture.objects.create(created_by=self.gustavo,note='Una idea con foto',state='idea',routed_to={'kind':'idea'})
        self.stored(capture=idea)                                                                # already on the table as his idea
        sent=Capture.objects.create(created_by=self.gustavo,state='dato_guardado',routed_to={'kind':'galeria'})
        third=self.stored(capture=sent)
        ideas=galeria_fotos.photo_ideas()
        self.assertEqual({i['id'] for i in ideas},{str(ready),str(sent.id)})
        by_id={i['id']:i for i in ideas}
        self.assertEqual([p['id'] for p in by_id[str(sent.id)]['photos']],[str(third.id)])
        self.assertEqual({p['id'] for p in by_id[str(ready)]['photos']},{str(first.id),str(second.id)})
        photo=by_id[str(ready)]['photos'][0]
        self.assertEqual({k:photo[k] for k in ('description','place','people','mood','alt','note','angles')},
            {'description':SEEN['descripcion'],'place':'café','people':3,'mood':'trabajo tranquilo','alt':SEEN['alt'],'note':'',
             'angles':['un día de trabajo fuera de la oficina']})
        self.assertNotIn('visible_text',photo)  # empty keys are left out
        # A photo whose every try failed no longer holds its group back: the described ones are offered.
        GalleryPhoto.objects.filter(upload_group=waiting,description='').update(description_attempts=galeria_fotos.MAX_ATTEMPTS)
        self.assertIn(str(waiting),{i['id'] for i in galeria_fotos.photo_ideas()})

    def test_a_piece_built_on_his_photos_keeps_them_and_every_stage_reads_what_they_show(self):
        group=uuid.uuid4();first=self.stored(group);second=self.stored(group,raw=png(color='#223344'))
        other=self.stored(uuid.uuid4())
        plan=answers(final=PHOTO_POST)
        # The director builds on the group but still answers an infographic: the code keeps his photos.
        plan['director'].update(ideas_used=[str(group)],thesis='What a day of work outside the office shows about scoping.')
        piece=self.plan(plan)
        self.assertEqual(piece.state,'ready',piece.note)
        self.assertEqual([c[0] for c in self.calls],STAGES)
        director=self.calls[0][1]
        offered={i['id']:i for i in director['photo_ideas_from_gustavo']}
        self.assertEqual(set(offered),{str(group),str(other.upload_group)})
        self.assertEqual({g['description'] for g in director['gallery']},{SEEN['descripcion']})
        self.assertTrue({str(first.id),str(second.id)}<={g['id'] for g in director['gallery'] if g['preferred']})
        self.assertIn('photo_ideas_from_',self.calls[0][2])
        evidence=[{'id':p['id'],'description':SEEN['descripcion'],'place':'café','people':3,'mood':'trabajo tranquilo','alt':SEEN['alt']}
                  for p in offered[str(group)]['photos']]
        self.assertEqual({p['id'] for p in evidence},{str(first.id),str(second.id)})
        self.assertEqual((piece.brief['photo_group'],piece.brief['photo_evidence']),(str(group),evidence))
        for purpose,data,system in self.calls[1:]:
            self.assertEqual(data['photo_evidence'],evidence,purpose)
            self.assertIn('photo_evidence',system,purpose)
        self.assertNotIn('photo_evidence',director)
        self.assertIn('NO es invented_experience',self.calls[4][2])
        self.assertEqual(set(piece.verification['context']),{'public_facts','private_guidance','orientation','photo_evidence'})
        # The image: his two photos, in the brief's order, with the stored alt; never the infographic the model answered.
        self.assertEqual((piece.brief['format'],piece.brief['image']['kind'],piece.image_kind),('foto','foto','foto'))
        self.assertEqual([p['id'] for p in piece.brief['image']['photos']],[p['id'] for p in evidence])
        rows=list(piece.images.order_by('position'))
        self.assertEqual([str(r.source_photo_id) for r in rows],[p['id'] for p in evidence])
        self.assertEqual({r.alt for r in rows},{SEEN['alt']})
        proposal=ActionProposal.objects.get(piece=piece)
        self.assertEqual(len(proposal.payload['media']['images']),2)  # both go out (LinkedIn's multi-image post)
        first.refresh_from_db();other.refresh_from_db()
        self.assertEqual((first.state,first.chosen_piece_id,other.state),('elegida',piece.id,'sin_usar'))
        self.assertEqual([i['id'] for i in galeria_fotos.photo_ideas()],[str(other.upload_group)])  # the group is taken
        # The lead reads what the photos show, and its question counts them as backing.
        with patch('team_backend.lider.ground_questions'):
            state,questions,_=lider._questions(proposal,'')
        self.assertEqual(state['fotos_del_post'],evidence)
        self.assertIn('fotos_del_post',questions['inventa']['instructions'])
        self.assertIn('una inferencia pequeña y natural',questions['inventa']['instructions'])

    def test_photos_the_director_does_not_build_on_are_only_gallery_candidates(self):
        group=uuid.uuid4();photo=self.stored(group)
        piece=self.plan(answers())
        self.assertEqual(piece.state,'ready')
        self.assertEqual([i['id'] for i in self.calls[0][1]['photo_ideas_from_gustavo']],[str(group)])
        self.assertTrue(all('photo_evidence' not in data for _,data,_ in self.calls))
        self.assertNotIn('photo_group',piece.brief);self.assertNotIn('photo_evidence',piece.brief)
        self.assertEqual(piece.image_kind,'infografia')
        self.assertEqual(set(piece.verification['context']),{'public_facts','private_guidance','orientation'})
        photo.refresh_from_db();self.assertEqual(photo.state,'sin_usar')
        proposal=ActionProposal.objects.get(piece=piece)
        with patch('team_backend.lider.ground_questions'):
            state,questions,_=lider._questions(proposal,'')
        self.assertNotIn('fotos_del_post',state)
        self.assertNotIn('fotos_del_post',questions['inventa']['instructions'])

    def test_a_piece_whose_photos_cannot_go_out_is_blocked_and_the_group_rests_after_two(self):
        group=uuid.uuid4();photo=self.stored(group,raw=b'not an image at all')
        plan=answers(final=PHOTO_POST);plan['director'].update(ideas_used=[str(group)])
        piece=self.plan(plan)
        # The text talks about the photo: without it the post does not go out with a card in its place.
        self.assertEqual(piece.state,'blocked',piece.note);self.assertIn(galeria_fotos.GONE,piece.note)
        self.assertFalse(ActionProposal.objects.filter(piece=piece).exists())
        photo.refresh_from_db()
        self.assertEqual((photo.state,photo.chosen_piece_id),('sin_usar',None))
        self.assertEqual([i['id'] for i in galeria_fotos.photo_ideas()],[str(group)])  # one more chance
        when=timezone.now()+timedelta(days=9)
        EditorialPiece.objects.create(account=self.official,slot_date=when.date(),scheduled_for=when,state='failed',
                                      brief={'photo_group':str(group)})
        self.assertEqual(galeria_fotos.photo_ideas(),[])

    def test_a_piece_with_none_of_its_photos_left_stops_before_any_image_is_paid(self):
        photo=self.stored(uuid.uuid4());piece=self.photo_piece(photo)
        GalleryPhoto.objects.filter(pk=photo.pk).delete()
        public,private=guardas.blocks()
        with patch('knowledge.providers.claude',side_effect=AssertionError('No paid call')):
            with self.assertRaisesMessage(ValueError,galeria_fotos.GONE):editorial._visual(piece,public,private)
        self.assertFalse(piece.images.exists())

    def photo_piece(self,*photos,image=None):
        when=timezone.now()+timedelta(days=30+EditorialPiece.objects.count())
        evidence=[{k:v for k,v in galeria_fotos.evidence(p).items() if k in galeria_fotos.EVIDENCE_KEYS} for p in photos]
        brief={'photo_group':str(photos[0].upload_group),'photo_evidence':evidence,'gallery_offered':[str(p.id) for p in photos],
               'image':image or {'kind':'infografia','reason':'Un dato protagonista','photos':[]}}
        return EditorialPiece.objects.create(account=self.official,slot_date=when.date(),scheduled_for=when,brief=brief,
            final_text=PHOTO_POST,verification={'verdict':'ready_for_execution','text_sha256':imagenes.sha(PHOTO_POST.encode())})

    def test_the_selector_cannot_swap_his_photos_for_another_image(self):
        group=uuid.uuid4();mine=self.stored(group);extra=self.stored(uuid.uuid4())
        piece=self.photo_piece(mine)
        piece.brief['gallery_offered'].append(str(extra.id));piece.save(update_fields=['brief'])
        entry=lambda p,alt:{'id':str(p.id),'reason':'Encaja','alt':alt,'edit':'none','edit_reason':'','instruction':'','instruction_kind':'none'}
        answered={'kind':'infografia','reason':'Un dato lo explica mejor','photos':[]}
        public,private=guardas.blocks()
        with patch('team_backend.connectors_images.available',return_value=True), \
                patch('team_backend.connectors_images.ImageConnector',return_value=FakeImageConnector()), \
                patch('knowledge.providers.claude',return_value={'text':json.dumps(answered)}) as model:
            editorial._visual(piece,public,private)
        model.assert_called_once()  # fixed to his photo before the «week already has its infographics» second look
        self.assertEqual(piece.image_kind,'foto')
        self.assertEqual([str(r.source_photo_id) for r in piece.images.all()],[str(mine.id)])
        # What the selector writes for a fixed photo is kept (its alt, its edit); any other photo is dropped.
        written={'kind':'foto','reason':'Sus fotos','photos':[entry(extra,'Another photo.'),entry(mine,'A laptop on a café table, seen from above.')]}
        fixed=galeria_fotos.fix_choice(written,piece.brief,{str(mine.id),str(extra.id)})
        self.assertEqual((fixed['reason'],fixed['photos']),('Sus fotos',[entry(mine,'A laptop on a café table, seen from above.')]))
        infografias.check_choice(fixed)
        # A piece that was not built on photos keeps whatever was chosen.
        self.assertEqual(galeria_fotos.fix_choice(answered,{'image':answered}),answered)
        self.assertEqual(galeria_fotos.unavailable(EditorialPiece(brief={}),set()),'')
        self.assertEqual(galeria_fotos.missing(EditorialPiece(brief={})),'')

    def test_a_described_photo_is_not_dropped_for_an_alt_that_sounds_like_experience(self):
        public,private=guardas.blocks()
        alt='Gustavo and my team at a café table.'
        described=self.stored(uuid.uuid4());bare=self.stored(uuid.uuid4(),description='')
        self.assertTrue(imagenes.alt_issues(alt,bare,public,private)[0])       # no description: the guard of before
        self.assertTrue(imagenes.alt_issues(alt,None,public,private)[0])
        hard,notes=imagenes.alt_issues(alt,described,public,private)
        self.assertEqual(hard,[]);self.assertTrue(notes)
        # A figure about his work that no fact holds stays hard, described or not.
        self.assertTrue(imagenes.alt_issues('We cut costs 40% with my team at this café.',described,public,private)[0])
        choice={'id':str(described.id),'reason':'Encaja','alt':alt,'edit':'none','edit_reason':'','instruction':'','instruction_kind':'none'}
        piece=self.photo_piece(described,image={'kind':'foto','reason':'Su foto','photos':[choice]})
        imagenes.prepare(piece,public,private,client=FakeImageConnector())
        row=piece.images.get()
        self.assertEqual((row.alt,str(row.source_photo_id)),(alt,str(described.id)))
        self.assertIn('nota: el texto alternativo suena a experiencia',row.reason)
        self.assertEqual(editor_visual.live_issues(piece,public,private),[])  # the binding applies the same rule

    def test_the_prompts_carry_the_photo_rules_only_with_the_switch_on(self):
        for name in ('director','redactor','lectores','seleccion','verificador','reparacion','retoque'):
            on=editorial.stage_system(name)
            with patch.dict(os.environ,{'GALLERY_PHOTO_IDEAS_ENABLED':'false'}):off=editorial.stage_system(name)
            self.assertEqual(on.replace(editorial.identidad.of().render(editorial.PHOTO_RULES[name]),''),off,name)
            self.assertNotEqual(on,off,name)
        with patch.dict(os.environ,{'GALLERY_PHOTO_IDEAS_ENABLED':'false'}):off=editor_visual.system()
        self.assertIn('brief.photo_evidence',editor_visual.system());self.assertNotIn('brief.photo_evidence',off)
        repair=editorial.stage_system('reparacion')
        self.assertIn('No quites ni generalices una referencia a las fotos',repair)

    def test_the_worker_runs_the_job_and_the_office_names_it(self):
        from team_backend import oficina_views
        photo=self.stored(description='')
        job,_=jobs.enqueue_operation(self.autobot,'describe_photos',{'photos':[str(photo.id)]})
        with self.describer():self.drain()
        job.refresh_from_db()
        self.assertEqual((job.state,job.result_status,job.execute),('complete','fotos:1/1',True))
        self.assertEqual(oficina_views.JOB_ROLES['describe_photos'],'editor_visual')
        self.assertEqual(oficina_views.DESCRIPTIONS['describe_photos'],'Mirando las fotos que subiste')
        self.assertIn('describe_photos',jobs.PAID_OPERATIONS)

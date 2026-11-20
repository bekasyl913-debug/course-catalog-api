"""Repeatable integration checks. Use only the disposable lab database.

python verify.py --reset-lab-data runs all experiments and restores seed data.
"""
import argparse
import asyncio
import importlib.util
import json
import logging
import subprocess
import sys
import types
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from strawberry.fastapi import GraphQLRouter

import counter
import graphql_api as gql
from config import settings
from db import engine, SessionLocal
from main import app

ROOT = Path(__file__).parent
results = {}
logging.getLogger("strawberry.execution").setLevel(logging.CRITICAL)

def sql_file(name):
    conn = engine.raw_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute((ROOT / name).read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()

def request(client, query, variables=None):
    r = client.post('/graphql', json={'query': query, 'variables': variables})
    assert r.status_code == 200, r.text
    return {'status': r.status_code, 'sql': int(r.headers['x-sql-queries']), 'body': r.json()}

def variant(source, name):
    module = types.ModuleType(name)
    sys.modules[name] = module
    exec(compile(source, f'<{name}>', 'exec'), module.__dict__)
    application = FastAPI()
    counter.install(application)
    application.include_router(module.graphql_app, prefix='/graphql')
    return TestClient(application)

def historical_source(subject):
    # Standard git on PATH, or the executable supplied by the caller.
    import os
    git = os.getenv('GIT_EXE', 'git')
    revision = subprocess.check_output([git, 'log', '--format=%H', '--grep='+subject, '-1'], cwd=ROOT, text=True).strip()
    if not revision:
        raise RuntimeError(f'Missing experiment checkpoint: {subject}')
    source = subprocess.check_output([git, 'show', f'{revision}:graphql_api.py'], cwd=ROOT, text=True)
    # Current Strawberry raises KeyError when clearing a key not yet cached.
    return source.replace('enrollments_of_course.clear(input.course_id)', 'enrollments_of_course.clear_all()').replace('enrollments_of_student.clear(int(input.student_id))', 'enrollments_of_student.clear_all()').replace('course.clear(id)', 'course.clear_all()')

def run():
    sql_file('seed.sql')
    client = TestClient(app)
    assert client.get('/courses').headers['x-sql-queries'] == '1'
    for path in ['/courses/nope', '/students/999', '/not-a-route']:
        r = client.get(path)
        assert r.status_code == 404 and r.headers['content-type'] == 'application/problem+json'
    r = client.put('/courses')
    assert r.status_code == 405 and 'allow' in r.headers
    cases = [('/students', {'name':'Aigerim Two','email':'aigerim@example.com'},409,'email-taken'),
             ('/enrollments', {'courseId':'ai-integration','studentId':3},409,'already-enrolled'),
             ('/enrollments', {'courseId':'nope','studentId':3},404,'course-not-found'),
             ('/enrollments', {'courseId':'web-security','studentId':999},404,'student-not-found'),
             ('/students', {'name':'N','email':'n@example.com'},422,None)]
    for path, data, status, slug in cases:
        r=client.post(path,json=data)
        assert r.status_code == status, r.text
        if slug: assert r.json()['type'].endswith(slug)
    results['rest_checks']='5/5; 404 and 405 Problem Details also passed'
    q='{ student(id: 2) { name enrollments { id course { title credits level } } } }'
    r=request(client,q)
    assert not r['body'].get('errors') and len(r['body']['data']['student']['enrollments'])==3, r
    assert r['sql']==3, r
    results['my_courses']=r
    mutation='mutation { enroll(input: {courseId:"web-security",studentId:"3"}) { enrollment { id course { title } } userErrors { code } } }'
    a=request(client,mutation);b=request(client,mutation)
    assert a['body']['data']['enroll']['enrollment'] is not None
    assert b['body']['data']['enroll']['userErrors'][0]['code']=='ALREADY_ENROLLED'
    like='mutation { likeCourse(id:"api-design") { course { likes } userErrors { code } } }'
    assert request(client,like)['body']['data']['likeCourse']['course']['likes']==12
    results['mutations']='successful enroll, duplicate rejection, and atomic like passed'
    sql_file('seed.sql')
    results['experiment_1']=request(client,'{ course(id:"api-design") { titel } }')
    assert results['experiment_1']['body']['data'] is None
    lazy_source=historical_source('Add SQL query counter')
    null_source=lazy_source.replace('-> CourseType | None:', '-> CourseType:')
    alias='{ a: course(id:"api-design") {title} b: course(id:"nope") {title} }'
    results['experiment_2']={'broken':request(variant(null_source,'nonnullable'),alias), 'fixed':request(client,alias)}
    assert results['experiment_2']['broken']['body']['data'] is None
    assert results['experiment_2']['fixed']['body']['data']['a'] is not None
    get_response=client.get('/graphql',params={'query':like})
    results['experiment_3']={'status':get_response.status_code,'body':get_response.text}
    assert get_response.status_code==400
    queries=['{ students { name enrollments { course {title} } } }','{ enrollments { id course {title} student {name} } }']
    lazy=variant(lazy_source,'lazy_baseline')
    results['experiment_4']={}
    for label, more in [('3 students',False),('20 students',True)]:
        sql_file('seed.sql')
        if more: sql_file('more_students.sql')
        before=[request(lazy,q) for q in queries]
        after=[request(client,q) for q in queries]
        assert [r['sql'] for r in after]==[3,3], after
        results['experiment_4'][label]={'before':[r['sql'] for r in before],'after':[r['sql'] for r in after]}
    sql_file('seed.sql')
    loader_source=historical_source('Load related objects')
    broken=loader_source.replace('return [groups[key] for key in keys]','return list(rows)')
    results['experiment_5']=request(variant(broken,'broken_loader'),queries[0])
    assert results['experiment_5']['body'].get('errors')
    cycle='query Cycle { student(id:2) { enrollments { student { enrollments { student { enrollments { id } } } } } } }'
    aliases='{ '+' '.join(f'a{i}: course(id:"api-design") {{title}}' for i in range(12))+' }'
    dangerous=[cycle, aliases, '{ courses(limit:-1) {id} }', '{ student(id:"abc") {name} }','{ student(id:"99999999999999999999") {name} }','{ __schema { queryType {name} } }']
    unprotected=variant(loader_source,'unprotected')
    results['experiment_6']={'before':[request(unprotected,q) for q in dangerous],'after':[request(client,q) for q in dangerous]}
    assert all(x['body'].get('errors') for x in results['experiment_6']['after'][:5])
    flood='mutation { '+' '.join(f'a{i}: likeCourse(id:"api-design") {{course {{likes}}}}' for i in range(12))+' }'
    results['flood']={'before':request(unprotected,flood),'after':request(client,flood)}
    assert results['flood']['before']['body']['data']['a11']['course']['likes']==23
    assert results['flood']['after']['sql']==0
    final_source=(ROOT/'graphql_api.py').read_text()
    no_intro=variant(final_source.replace('if not settings.graphql_introspection:', 'if True:'),'no_introspection')
    results['experiment_7']={'introspection':request(no_intro,dangerous[-1]),'normal':request(no_intro,q), 'hint':request(no_intro,'{course(id:"api-design"){titel}}')}
    assert results['experiment_7']['introspection']['body'].get('errors')
    assert results['experiment_7']['normal']['body']['data']['student'] is not None
    # Ordering, missing keys and duplicate keys in a real batch.
    async def loaders():
        with SessionLocal() as db:
            loader=gql.batch_loader(db,gql.Course.id)
            rows=await loader.load_many(['web-security','missing','api-design','web-security'])
            assert [r.id if r else None for r in rows]==['web-security',None,'api-design','web-security']
            many=gql.batch_loader(db,gql.Enrollment.student_id,many=True)
            assert await many.load(999)==[]
    asyncio.run(loaders())
    # Independent requests cannot share counters, sessions or loader caches.
    async def concurrent():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            rs=await asyncio.gather(*(c.post('/graphql',json={'query':queries[0]}) for _ in range(8)))
            assert all(r.headers['x-sql-queries']=='3' and not r.json().get('errors') for r in rs)
    asyncio.run(concurrent())
    results['extra_checks']='loader key order, absent keys, duplicate keys, eight parallel request counters passed'
    sql_file('seed.sql')
    rest_responses=[client.get('/students/2'),client.get('/students/2/enrollments')]
    rest_responses += [client.get('/courses/'+e['courseId']) for e in rest_responses[1].json()]
    g=client.post('/graphql',json={'query':q})
    results['measurement']={}
    for name,rs,rounds in [('REST',rest_responses,2),('GraphQL',[g],1)]:
        results['measurement'][name]={'requests':len(rs),'rounds':rounds,'bytes':sum(len(r.content) for r in rs),'sql':sum(int(r.headers['x-sql-queries']) for r in rs)}
    assert results['measurement']['REST']['sql']==5
    assert results['measurement']['GraphQL']['sql']==3
    (ROOT/'verification-results.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(results['measurement'],indent=2))
    print('PASS: REST, mutations, DataLoaders, protections, experiments 1-7, concurrent request isolation')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reset-lab-data',action='store_true',required=True)
    parser.parse_args()
    try:
        run()
    finally:
        sql_file('seed.sql')

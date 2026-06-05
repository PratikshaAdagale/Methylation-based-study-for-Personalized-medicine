import os
from flask import Flask, render_template, jsonify, request
from pymongo import MongoClient
from bson import ObjectId
from flask.json.provider import DefaultJSONProvider

app = Flask(__name__)

MONGODB_URI = os.environ.get('MONGODB_URI', 'mongodb://localhost:27017')
client = MongoClient(MONGODB_URI)
db = client['healthcare_dashboard']


class MongoJSONProvider(DefaultJSONProvider):
    def default(self, o):
        if isinstance(o, ObjectId):
            return str(o)
        return super().default(o)

app.json_provider_class = MongoJSONProvider
app.json = MongoJSONProvider(app)


def get_overview_stats():
    heart_total   = db.heart_disease.count_documents({})
    stroke_total  = db.stroke_data.count_documents({})
    heart_positive  = db.heart_disease.count_documents({'target': 1})
    stroke_positive = db.stroke_data.count_documents({'stroke': 1})
    cleveland_count = db.heart_disease.count_documents({'source': 'Cleveland'})
    va_count        = db.heart_disease.count_documents({'source': 'Virginia'})
    return {
        'heart_total':    heart_total,
        'stroke_total':   stroke_total,
        'heart_positive': heart_positive,
        'heart_negative': heart_total - heart_positive,
        'stroke_positive': stroke_positive,
        'stroke_negative': stroke_total - stroke_positive,
        'heart_rate':  round(heart_positive  / heart_total  * 100, 1) if heart_total  > 0 else 0,
        'stroke_rate': round(stroke_positive / stroke_total * 100, 1) if stroke_total > 0 else 0,
        'cleveland_count': cleveland_count,
        'va_count': va_count,
    }


@app.route('/')
def index():
    stats = get_overview_stats()
    return render_template('index.html', stats=stats)


@app.route('/heart-disease')
def heart_disease():
    page     = max(1, int(request.args.get('page', 1)))
    per_page = 20
    skip     = (page - 1) * per_page
    total    = db.heart_disease.count_documents({})
    records  = list(db.heart_disease.find({}, {'_id': 0}).skip(skip).limit(per_page))
    total_pages = max(1, (total + per_page - 1) // per_page)
    return render_template('heart_disease.html',
                           records=records,
                           page=page,
                           total_pages=total_pages,
                           total=total)


@app.route('/stroke')
def stroke():
    page     = max(1, int(request.args.get('page', 1)))
    per_page = 20
    skip     = (page - 1) * per_page
    total    = db.stroke_data.count_documents({})
    records  = list(db.stroke_data.find({}, {'_id': 0}).skip(skip).limit(per_page))
    total_pages = max(1, (total + per_page - 1) // per_page)
    return render_template('stroke.html',
                           records=records,
                           page=page,
                           total_pages=total_pages,
                           total=total)


@app.route('/models')
def models():
    return render_template('models.html')


# ── API: Heart Disease ──────────────────────────────────────────────────────

@app.route('/api/heart/age-distribution')
def heart_age_dist():
    pipeline = [
        {'$group': {
            '_id': {'$concat': [
                {'$toString': {'$floor': {'$divide': ['$age', 10]}}},
                '0s'
            ]},
            'total':    {'$sum': 1},
            'positive': {'$sum': '$target'},
            'min_age':  {'$min': '$age'}
        }},
        {'$sort': {'min_age': 1}}
    ]
    raw = list(db.heart_disease.aggregate(pipeline))
    return jsonify({
        'labels':    [r['_id'] for r in raw],
        'totals':    [r['total'] for r in raw],
        'positives': [r['positive'] for r in raw]
    })


@app.route('/api/heart/target-distribution')
def heart_target_dist():
    pos = db.heart_disease.count_documents({'target': 1})
    neg = db.heart_disease.count_documents({'target': 0})
    return jsonify({'labels': ['Heart Disease', 'No Disease'], 'values': [pos, neg]})


@app.route('/api/heart/sex-distribution')
def heart_sex_dist():
    pipeline = [{'$group': {'_id': {'sex': '$sex', 'target': '$target'}, 'count': {'$sum': 1}}}]
    raw  = list(db.heart_disease.aggregate(pipeline))
    data = {'male_pos': 0, 'male_neg': 0, 'female_pos': 0, 'female_neg': 0}
    for r in raw:
        s, t = r['_id']['sex'], r['_id']['target']
        if   s == 1 and t == 1: data['male_pos']   = r['count']
        elif s == 1 and t == 0: data['male_neg']   = r['count']
        elif s == 0 and t == 1: data['female_pos'] = r['count']
        elif s == 0 and t == 0: data['female_neg'] = r['count']
    return jsonify(data)


@app.route('/api/heart/source-distribution')
def heart_source_dist():
    pipeline = [{'$group': {'_id': '$source', 'count': {'$sum': 1}, 'positive': {'$sum': '$target'}}}]
    return jsonify(list(db.heart_disease.aggregate(pipeline)))


@app.route('/api/heart/cp-distribution')
def heart_cp_dist():
    cp_labels = {1: 'Typical Angina', 2: 'Atypical Angina', 3: 'Non-Anginal', 4: 'Asymptomatic'}
    pipeline  = [
        {'$group': {'_id': '$cp', 'count': {'$sum': 1}, 'positive': {'$sum': '$target'}}},
        {'$sort': {'_id': 1}}
    ]
    raw = list(db.heart_disease.aggregate(pipeline))
    return jsonify({
        'labels':    [cp_labels.get(int(r['_id']), f'CP {r["_id"]}') for r in raw],
        'totals':    [r['count']    for r in raw],
        'positives': [r['positive'] for r in raw]
    })


@app.route('/api/heart/feature-stats')
def heart_feature_stats():
    pipeline = [{'$group': {
        '_id': '$target',
        'avg_age':      {'$avg': '$age'},
        'avg_chol':     {'$avg': '$chol'},
        'avg_trestbps': {'$avg': '$trestbps'},
        'avg_thalach':  {'$avg': '$thalach'},
        'avg_oldpeak':  {'$avg': '$oldpeak'},
    }}]
    raw    = list(db.heart_disease.aggregate(pipeline))
    result = {}
    for r in raw:
        key = 'disease' if r['_id'] == 1 else 'no_disease'
        result[key] = {k: round(v, 1) for k, v in r.items() if k != '_id'}
    return jsonify(result)


# ── API: Stroke ─────────────────────────────────────────────────────────────

@app.route('/api/stroke/age-distribution')
def stroke_age_dist():
    pipeline = [
        {'$match': {'age': {'$gte': 0, '$lte': 110}}},
        {'$group': {
            '_id': {'$concat': [
                {'$toString': {'$multiply': [{'$floor': {'$divide': ['$age', 20]}}, 20]}},
                '-',
                {'$toString': {'$add': [{'$multiply': [{'$floor': {'$divide': ['$age', 20]}}, 20]}, 19]}}
            ]},
            'total':   {'$sum': 1},
            'strokes': {'$sum': '$stroke'},
            'min_age': {'$min': '$age'}
        }},
        {'$sort': {'min_age': 1}}
    ]
    raw = list(db.stroke_data.aggregate(pipeline))
    return jsonify({
        'labels':  [r['_id']    for r in raw],
        'totals':  [r['total']  for r in raw],
        'strokes': [r['strokes'] for r in raw]
    })


@app.route('/api/stroke/gender-distribution')
def stroke_gender_dist():
    pipeline = [
        {'$match': {'gender': {'$in': ['Male', 'Female']}}},
        {'$group': {'_id': {'gender': '$gender', 'stroke': '$stroke'}, 'count': {'$sum': 1}}}
    ]
    raw  = list(db.stroke_data.aggregate(pipeline))
    data = {'male_stroke': 0, 'male_no': 0, 'female_stroke': 0, 'female_no': 0}
    for r in raw:
        g, s = r['_id']['gender'], r['_id']['stroke']
        if   g == 'Male'   and s == 1: data['male_stroke']   = r['count']
        elif g == 'Male'   and s == 0: data['male_no']       = r['count']
        elif g == 'Female' and s == 1: data['female_stroke'] = r['count']
        elif g == 'Female' and s == 0: data['female_no']     = r['count']
    return jsonify(data)


@app.route('/api/stroke/risk-factors')
def stroke_risk_factors():
    total = db.stroke_data.count_documents({'stroke': 1})
    return jsonify({
        'labels': ['Hypertension', 'Heart Disease', 'Smoker', 'Ever Married', 'Urban Resident'],
        'values': [
            db.stroke_data.count_documents({'hypertension': 1,          'stroke': 1}),
            db.stroke_data.count_documents({'heart_disease': 1,         'stroke': 1}),
            db.stroke_data.count_documents({'smoking_status': 'smokes', 'stroke': 1}),
            db.stroke_data.count_documents({'ever_married': 'Yes',      'stroke': 1}),
            db.stroke_data.count_documents({'Residence_type': 'Urban',  'stroke': 1}),
        ],
        'total_strokes': total
    })


@app.route('/api/stroke/smoking-distribution')
def stroke_smoking_dist():
    pipeline = [
        {'$group': {'_id': '$smoking_status', 'total': {'$sum': 1}, 'strokes': {'$sum': '$stroke'}}},
        {'$sort': {'strokes': -1}}
    ]
    raw = list(db.stroke_data.aggregate(pipeline))
    return jsonify({
        'labels':  [r['_id']    for r in raw],
        'totals':  [r['total']  for r in raw],
        'strokes': [r['strokes'] for r in raw]
    })


@app.route('/api/stroke/work-type')
def stroke_work_type():
    pipeline = [
        {'$group': {'_id': '$work_type', 'total': {'$sum': 1}, 'strokes': {'$sum': '$stroke'}}},
        {'$sort': {'strokes': -1}}
    ]
    raw = list(db.stroke_data.aggregate(pipeline))
    return jsonify({
        'labels':  [r['_id']    for r in raw],
        'strokes': [r['strokes'] for r in raw]
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)

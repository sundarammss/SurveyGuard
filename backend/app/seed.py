import json
import random
from datetime import datetime, timedelta
import pandas as pd
from app.database import SessionLocal, engine, Base
from app.models import User, Survey, Question, BranchRule, Response, Answer, FraudScore
from app.auth import hash_password
from app.services.fraud_service import score_survey_responses

def seed_db():
    print("Creating tables if they don't exist...")
    Base.metadata.create_all(bind=engine)
    
    db = SessionLocal()
    try:
        # Create Admin
        admin = db.query(User).filter(User.email == 'admin@surveyguard.org').first()
        if not admin:
            admin = User(
                name='Dr. Sarah Chen',
                email='admin@surveyguard.org',
                password_hash=hash_password('admin123'),
                role='admin'
            )
            db.add(admin)
            db.commit()
            print("Admin created.")

        # Create Organization User
        org = db.query(User).filter(User.email == 'org@surveyguard.org').first()
        if not org:
            org = User(
                name='Global Health Org',
                email='org@surveyguard.org',
                password_hash=hash_password('org123'),
                role='organization'
            )
            db.add(org)
            db.commit()
            print("Organization User created.")

        # Create Enumerators
        enumerators_data = [
            {'name': 'Priya Sharma', 'email': 'priya@surveyguard.org'},
            {'name': 'David Okoye', 'email': 'david@surveyguard.org'},
            {'name': 'Maria Santos', 'email': 'maria@surveyguard.org'},
            {'name': 'James Nguyen', 'email': 'james@surveyguard.org'},
            {'name': 'Fatima Hassan', 'email': 'fatima@surveyguard.org'},
        ]
        enumerators = []
        for e_data in enumerators_data:
            enum = db.query(User).filter(User.email == e_data['email']).first()
            if not enum:
                enum = User(
                    name=e_data['name'],
                    email=e_data['email'],
                    password_hash=hash_password('pass123'),
                    role='enumerator'
                )
                db.add(enum)
                db.commit()
            enumerators.append(enum)
        print("Enumerators created.")

        # Create Surveys
        survey1 = db.query(Survey).filter(Survey.title == 'Household Water & Sanitation Survey').first()
        if not survey1:
            survey1 = Survey(title='Household Water & Sanitation Survey', description='Assessment of household water access and sanitation practices.', created_by=admin.id)
            db.add(survey1)
            db.commit()

            questions_data = [
                {'text': 'What is your primary source of drinking water?', 'type': 'single_select', 'options_json': json.dumps(['Tap', 'Well', 'River/Stream', 'Bottled']), 'order': 1},
                {'text': 'How deep is the well?', 'type': 'single_select', 'options_json': json.dumps(['< 10m', '10-30m', '> 30m', 'Do not know']), 'order': 2},
                {'text': 'Do you treat your water before drinking?', 'type': 'single_select', 'options_json': json.dumps(['Yes', 'No']), 'order': 3},
                {'text': 'Which treatment methods do you use?', 'type': 'multi_select', 'options_json': json.dumps(['Boiling', 'Bleach/Chlorine', 'Filter', 'Solar disinfection']), 'order': 4},
                {'text': 'How long does it take to fetch water (round trip)?', 'type': 'single_select', 'options_json': json.dumps(['< 15 mins', '15-30 mins', '30-60 mins', '> 60 mins']), 'order': 5},
                {'text': 'What type of sanitation facility does your household use?', 'type': 'single_select', 'options_json': json.dumps(['Flush toilet', 'Pit latrine', 'Composting toilet', 'None/Open defecation']), 'order': 6},
                {'text': 'Is the facility shared with other households?', 'type': 'single_select', 'options_json': json.dumps(['Yes', 'No']), 'order': 7},
                {'text': 'Any additional comments about water access?', 'type': 'free_text', 'options_json': None, 'order': 8, 'ai_generated': True},
            ]
            questions = []
            for q in questions_data:
                question = Question(survey_id=survey1.id, **q)
                db.add(question)
                db.commit()
                questions.append(question)
            
            # Branch Rules
            rule1 = BranchRule(survey_id=survey1.id, from_question_id=questions[0].id, condition_json=json.dumps({"question_id": questions[0].id, "operator": "equals", "value": "Well"}), to_question_id=questions[1].id)
            rule2 = BranchRule(survey_id=survey1.id, from_question_id=questions[2].id, condition_json=json.dumps({"question_id": questions[2].id, "operator": "equals", "value": "Yes"}), to_question_id=questions[3].id)
            db.add_all([rule1, rule2])
            db.commit()
            print("Survey 1 created.")

        survey2 = db.query(Survey).filter(Survey.title == 'Agricultural Practices Assessment').first()
        if not survey2:
            survey2 = Survey(title='Agricultural Practices Assessment', description='Survey on farming techniques and crop yield.', created_by=admin.id)
            db.add(survey2)
            db.commit()
            q1 = Question(survey_id=survey2.id, text='Primary crop grown?', type='single_select', options_json=json.dumps(['Corn', 'Wheat', 'Rice', 'Soybeans']), order=1)
            q2 = Question(survey_id=survey2.id, text='Do you use fertilizers?', type='single_select', options_json=json.dumps(['Yes', 'No']), order=2)
            db.add_all([q1, q2])
            db.commit()
            print("Survey 2 created.")
        
        survey3 = db.query(Survey).filter(Survey.title == 'Community Health Survey').first()
        if not survey3:
            survey3 = Survey(title='Community Health Survey', description='General health and well-being.', created_by=admin.id)
            db.add(survey3)
            db.commit()
            print("Survey 3 created.")

        # Create Responses
        if db.query(Response).count() == 0:
            print("Creating responses...")
            base_lat, base_lng = 12.9716, 77.5946 # Bangalore
            
            for i in range(50):
                enum = random.choice(enumerators)
                duration = random.uniform(600, 1800) # 10-30 mins
                is_anomalous = i < 4
                
                lat = base_lat + random.uniform(-0.05, 0.05)
                lng = base_lng + random.uniform(-0.05, 0.05)
                
                if is_anomalous:
                    if i == 0:
                        duration = 120 # Very fast
                    elif i == 1:
                        pass # Straightlined (handled in answers)
                    elif i == 2:
                        lat, lng = base_lat + 10.0, base_lng + 10.0 # GPS far away
                    elif i == 3:
                        pass # Duplicate (handled in answers)

                response = Response(
                    survey_id=survey1.id,
                    enumerator_id=enum.id,
                    submitted_at=datetime.utcnow() - timedelta(days=random.randint(0, 10)),
                    duration_seconds=duration,
                    gps_lat=lat,
                    gps_lng=lng
                )
                db.add(response)
                db.commit()

                # Create Answers
                questions = db.query(Question).filter(Question.survey_id == survey1.id).order_by(Question.order).all()
                for q in questions:
                    val = "Some answer"
                    if q.type == 'single_select':
                        opts = json.loads(q.options_json)
                        val = random.choice(opts)
                        if is_anomalous and i == 1:
                            val = opts[0] # Straightlining
                        if is_anomalous and i == 3 and db.query(Answer).first():
                             # Simulate duplicate by hardcoding
                             val = opts[-1]

                    ans = Answer(
                        response_id=response.id,
                        question_id=q.id,
                        value=val,
                        answer_duration_seconds=duration / len(questions)
                    )
                    db.add(ans)
                db.commit()
            
            print("Running initial fraud scoring...")
            try:
                score_survey_responses(survey1.id, db)
                print("Fraud scoring complete.")
            except Exception as e:
                print(f"Fraud scoring failed (might need more data or different model setup): {e}")

        print("Seed data insertion complete!")
        
    finally:
        db.close()

if __name__ == '__main__':
    seed_db()

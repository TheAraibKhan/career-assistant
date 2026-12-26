"""ATS (Applicant Tracking System) Resume Scoring Service."""

import re
from typing import Dict, List, Tuple


class ATSScorer:
    """Score resumes based on ATS (Applicant Tracking System) standards."""
    
    # ATS keywords that improve parsing and match
    ATS_KEYWORDS = {
        'contact': ['phone', 'email', 'linkedin', 'github', 'portfolio', 'website'],
        'format': ['section', 'header', 'bold', 'standard', 'clean'],
        'skills': ['technical skills', 'hard skills', 'software', 'tools', 'languages'],
        'experience': ['work experience', 'professional experience', 'employment', 'position', 'role'],
        'education': ['education', 'bachelor', 'master', 'phd', 'degree', 'university', 'college'],
        'achievements': ['achievement', 'accomplishment', 'result', 'success', 'improved', 'increased'],
        'metrics': ['%', '$', 'increased', 'decreased', 'improved', 'reduced', 'grew', '2x', '3x']
    }
    
    # Common ATS parsing blockers
    ATS_BLOCKERS = {
        'images': ['.jpg', '.jpeg', '.png', '.gif', 'image', 'logo'],
        'tables': ['table', 'tabular'],
        'graphics': ['chart', 'graph', 'visual', 'infographic'],
        'headers_footers': ['header', 'footer', 'page number'],
        'special_chars': ['©', '®', '™', '†', '‡'],
        'columns': ['column', 'columnar', 'multi-column'],
    }
    
    @staticmethod
    def score_resume(parsed_resume_data: Dict) -> Dict:
        """Calculate comprehensive ATS score (0-100)."""
        
        skills = parsed_resume_data.get('skills', [])
        has_experience = parsed_resume_data.get('has_experience', False)
        education = parsed_resume_data.get('education', [])
        text_length = parsed_resume_data.get('text_length', 0)
        text = parsed_resume_data.get('text', '')
        
        score = 0
        categories = {}
        
        # 1. Contact Information (10 points)
        contact_score = ATSScorer._score_contact_info(text)
        score += contact_score
        categories['contact_info'] = contact_score
        
        # 2. Professional Summary/Objective (5 points)
        summary_score = ATSScorer._score_summary(text)
        score += summary_score
        categories['summary'] = summary_score
        
        # 3. Skills Section (15 points)
        skills_score = ATSScorer._score_skills_section(skills, text)
        score += skills_score
        categories['skills'] = skills_score
        
        # 4. Work Experience (20 points)
        experience_score = ATSScorer._score_experience(text, has_experience)
        score += experience_score
        categories['experience'] = experience_score
        
        # 5. Education (10 points)
        education_score = ATSScorer._score_education(education, text)
        score += education_score
        categories['education'] = education_score
        
        # 6. Quantifiable Achievements (15 points)
        metrics_score = ATSScorer._score_metrics(text)
        score += metrics_score
        categories['metrics'] = metrics_score
        
        # 7. Format & Readability (10 points)
        format_score = ATSScorer._score_format(text_length, text)
        score += format_score
        categories['format'] = format_score
        
        # 8. Keywords & Relevance (15 points)
        keywords_score = ATSScorer._score_keywords(text, skills)
        score += keywords_score
        categories['keywords'] = keywords_score
        
        return {
            'ats_score': min(100, score),
            'categories': categories,
            'recommendations': ATSScorer._generate_recommendations(score, categories, text, skills),
            'blockers': ATSScorer._identify_blockers(text),
            'strengths': ATSScorer._identify_strengths(score, categories)
        }
    
    @staticmethod
    def _score_contact_info(text: str) -> int:
        """Score presence and clarity of contact information."""
        score = 0
        text_lower = text.lower()
        
        # Email
        if re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text):
            score += 3
        
        # Phone
        if re.search(r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text):
            score += 2
        
        # LinkedIn
        if 'linkedin' in text_lower:
            score += 2
        
        # GitHub/Portfolio
        if 'github' in text_lower or 'portfolio' in text_lower:
            score += 2
        
        # Location/City
        if re.search(r'\b(?:New York|Los Angeles|Chicago|Houston|Phoenix|Philadelphia|San Antonio|San Diego|Dallas|San Jose)\b', text, re.IGNORECASE):
            score += 1
        
        return min(score, 10)
    
    @staticmethod
    def _score_summary(text: str) -> int:
        """Score presence and quality of professional summary."""
        score = 0
        text_lower = text.lower()
        
        # Check for summary/objective section
        if any(keyword in text_lower for keyword in ['professional summary', 'objective', 'about', 'profile']):
            score += 3
            
            # Check length (should be 2-3 sentences)
            summary_match = re.search(
                r'(?:professional summary|objective|about|profile)[:\s]+([^\.]*\.){2,3}',
                text_lower, re.IGNORECASE
            )
            if summary_match:
                score += 2
        
        return min(score, 5)
    
    @staticmethod
    def _score_skills_section(skills: List[str], text: str) -> int:
        """Score skills section presence and clarity."""
        score = 0
        text_lower = text.lower()
        
        # Dedicated skills section
        if 'skills' in text_lower or 'technical skills' in text_lower:
            score += 5
        
        # Number of skills
        if len(skills) >= 10:
            score += 5
        elif len(skills) >= 5:
            score += 3
        elif len(skills) > 0:
            score += 1
        
        # Skills properly categorized
        if any(cat in text_lower for cat in ['programming', 'languages', 'tools', 'software', 'frameworks']):
            score += 3
        
        # Skill keywords appear multiple times (shows reinforcement)
        if len(skills) > 0:
            skill_count = sum(1 for skill in skills if text_lower.count(skill.lower()) > 1)
            if skill_count >= len(skills) * 0.5:  # At least 50% of skills mentioned multiple times
                score += 2
        
        return min(score, 15)
    
    @staticmethod
    def _score_experience(text: str, has_experience: bool) -> int:
        """Score work experience section."""
        score = 0
        text_lower = text.lower()
        
        if has_experience or any(keyword in text_lower for keyword in ['work experience', 'professional experience', 'employment']):
            score += 5
        
        # Date ranges
        year_pattern = r'(19|20)\d{2}'
        years = re.findall(year_pattern, text)
        if len(years) >= 4:  # At least 2 date ranges
            score += 5
        elif len(years) >= 2:
            score += 3
        
        # Company names
        company_keywords = ['inc', 'corp', 'ltd', 'llc', 'company', 'corporation']
        if any(keyword in text_lower for keyword in company_keywords):
            score += 3
        
        # Job titles
        job_keywords = ['engineer', 'developer', 'manager', 'analyst', 'specialist', 'director', 'lead', 'architect']
        if any(keyword in text_lower for keyword in job_keywords):
            score += 4
        
        # Action verbs
        action_verbs = ['led', 'managed', 'developed', 'designed', 'implemented', 'improved', 'created', 'built', 'delivered']
        if sum(1 for verb in action_verbs if verb in text_lower) >= 3:
            score += 3
        
        return min(score, 20)
    
    @staticmethod
    def _score_education(education: List[str], text: str) -> int:
        """Score education section."""
        score = 0
        text_lower = text.lower()
        
        if 'education' in text_lower:
            score += 3
        
        # Degree present
        if len(education) > 0:
            score += 4
        
        # Major/Field of study
        if any(field in text_lower for field in ['computer science', 'engineering', 'mathematics', 'business', 'data science']):
            score += 2
        
        # University/College name
        if any(keyword in text_lower for keyword in ['university', 'college', 'institute']):
            score += 1
        
        return min(score, 10)
    
    @staticmethod
    def _score_metrics(text: str) -> int:
        """Score presence of quantifiable achievements."""
        score = 0
        text_lower = text.lower()
        
        # Numbers and percentages
        numbers = re.findall(r'\d+[%x]?', text)
        if len(numbers) >= 10:
            score += 5
        elif len(numbers) >= 5:
            score += 3
        elif len(numbers) > 0:
            score += 1
        
        # Action words with metrics
        metric_phrases = [
            r'increased.*\d+',
            r'improved.*\d+',
            r'reduced.*\d+',
            r'grew.*\d+',
            r'saved.*\$',
            r'generated.*\$',
            r'delivered.*\d+',
            r'managed.*\d+'
        ]
        metric_count = sum(1 for phrase in metric_phrases if re.search(phrase, text_lower))
        if metric_count >= 3:
            score += 5
        elif metric_count >= 1:
            score += 3
        
        # Dollar amounts
        if re.search(r'\$\d+', text):
            score += 3
        
        # ROI/Performance metrics
        if any(keyword in text_lower for keyword in ['roi', 'conversion', 'efficiency', 'productivity', 'revenue']):
            score += 2
        
        return min(score, 15)
    
    @staticmethod
    def _score_format(text_length: int, text: str) -> int:
        """Score resume format and readability."""
        score = 0
        
        # Length (1-2 pages ≈ 350-1100 words)
        words = len(text.split()) if text else 0
        if 350 <= words <= 1100:
            score += 5
        elif 200 <= words < 1600:
            score += 3
        elif words >= 1600:
            score += 2  # Too long
        else:
            score += 1  # Too short
        
        # Line breaks and structure
        lines = text.split('\n')
        if 20 <= len(lines) <= 100:
            score += 3
        
        # Section headers (clear structure)
        headers = ['experience', 'education', 'skills', 'summary', 'projects', 'certifications']
        if sum(1 for header in headers if header in text.lower()) >= 3:
            score += 2
        
        return min(score, 10)
    
    @staticmethod
    def _score_keywords(text: str, skills: List[str]) -> int:
        """Score keyword optimization and relevance."""
        score = 0
        text_lower = text.lower()
        
        # Industry keywords
        industry_count = sum(1 for keyword in ATSScorer.ATS_KEYWORDS['skills'] 
                           if keyword in text_lower)
        if industry_count >= 3:
            score += 5
        
        # Action verbs
        action_verbs = ['achieved', 'led', 'managed', 'designed', 'implemented', 'developed']
        action_count = sum(1 for verb in action_verbs if verb in text_lower)
        if action_count >= 4:
            score += 5
        
        # Skills reinforcement
        if len(skills) > 0:
            skill_mentions = sum(1 for skill in skills if text_lower.count(skill.lower()) > 1)
            if skill_mentions >= len(skills) * 0.7:
                score += 3
        
        # Technical depth
        if any(keyword in text_lower for keyword in ['api', 'database', 'framework', 'architecture', 'algorithm']):
            score += 2
        
        return min(score, 15)
    
    @staticmethod
    def _generate_recommendations(score: int, categories: Dict, text: str, skills: List[str]) -> List[str]:
        """Generate ATS improvement recommendations."""
        recommendations = []
        text_lower = text.lower()
        
        if categories.get('contact_info', 0) < 8:
            recommendations.append("Add clear contact information (email, phone, LinkedIn) at the top")
        
        if categories.get('summary', 0) < 4:
            recommendations.append("Add a professional summary (2-3 sentences) highlighting your career focus")
        
        if categories.get('skills', 0) < 12:
            recommendations.append("Create a dedicated 'Skills' section with at least 10-15 technical skills")
        
        if categories.get('experience', 0) < 15:
            recommendations.append("Clearly list work experience with job titles, company names, and dates")
        
        if categories.get('education', 0) < 8:
            recommendations.append("Include your education details (degree, field, university)")
        
        if categories.get('metrics', 0) < 10:
            recommendations.append("Add quantifiable achievements with numbers, percentages, or dollar amounts")
        
        if categories.get('format', 0) < 7:
            recommendations.append("Optimize resume length (keep to 1-2 pages with clear sections)")
        
        if categories.get('keywords', 0) < 12:
            recommendations.append("Add industry-specific keywords related to your target roles")
        
        if score < 50:
            recommendations.insert(0, "This resume needs significant restructuring for ATS optimization")
        elif score < 70:
            recommendations.insert(0, "This resume has moderate ATS issues that should be addressed")
        
        return recommendations[:5]  # Top 5 recommendations
    
    @staticmethod
    def _identify_blockers(text: str) -> List[str]:
        """Identify ATS-blocking elements."""
        blockers = []
        text_lower = text.lower()
        
        # Check for common blockers
        if re.search(r'\.jpg|\.jpeg|\.png|\.gif|image|logo', text_lower):
            blockers.append("Contains images or graphics (may not parse)")
        
        if re.search(r'table|tabular', text_lower):
            blockers.append("Uses tables for layout (may cause parsing issues)")
        
        if re.search(r'©|®|™', text):
            blockers.append("Contains special characters that ATS may not recognize")
        
        if 'column' in text_lower:
            blockers.append("Uses columnar layout (may confuse ATS parsing)")
        
        if re.search(r'[A-Z]{10,}', text):  # ALL CAPS sections
            blockers.append("Contains excessive all-caps text")
        
        return blockers
    
    @staticmethod
    def _identify_strengths(score: int, categories: Dict) -> List[str]:
        """Identify ATS strengths in the resume."""
        strengths = []
        
        if categories.get('contact_info', 0) >= 8:
            strengths.append("Excellent contact information placement")
        
        if categories.get('skills', 0) >= 12:
            strengths.append("Strong skills section with good coverage")
        
        if categories.get('experience', 0) >= 15:
            strengths.append("Clear work experience with proper formatting")
        
        if categories.get('metrics', 0) >= 10:
            strengths.append("Good use of quantifiable achievements")
        
        if categories.get('keywords', 0) >= 12:
            strengths.append("Excellent keyword optimization")
        
        if score >= 80:
            strengths.append("Overall ATS-friendly resume structure")
        
        return strengths if strengths else ["Resume has potential for ATS parsing"]


def get_ats_score(parsed_resume_data: Dict) -> Dict:
    """Get ATS score for a parsed resume."""
    return ATSScorer.score_resume(parsed_resume_data)


def score_ats(text: str, target_role: str = "Software Engineer") -> Dict:
    """Convenience wrapper: compute real ATS score & details directly from raw resume text."""
    import re
    raw = text or ""
    lower = raw.lower()
    words = len(raw.split())

    sections_found = []
    for name, patterns in {
        'contact': [r'[\w\.-]+@[\w\.-]+\.\w+', r'\+?\d[\d\s\-()]{7,}'],
        'summary': [r'\b(summary|objective|profile|about)\b'],
        'experience': [r'\b(experience|employment|work history|internship)\b'],
        'education': [r'\b(education|b\.?tech|b\.?s\.?|bachelor|master|university|college)\b'],
        'skills': [r'\b(skills|technologies|tools|competencies)\b'],
    }.items():
        if any(re.search(p, lower) for p in patterns):
            sections_found.append(name)

    action_verbs = ['built', 'developed', 'designed', 'implemented', 'led', 'managed', 'improved',
                    'created', 'reduced', 'increased', 'deployed', 'optimized', 'automated', 'shipped', 'analyzed']
    verbs_found = [v for v in action_verbs if re.search(r'\b' + v + r'\b', lower)]
    has_metrics = bool(re.search(r'\d+[%xKMB+]|\$\d+|\d+\s*(users|ms|sec|hours|days|projects)', raw))
    bullet_lines = [l.strip() for l in raw.splitlines() if re.match(r'^[-•*▪●]\s+', l.strip())]

    if 350 <= words <= 1100:
        length_score = 15
    elif 200 <= words <= 1600:
        length_score = 11
    else:
        length_score = 6

    sections_score = min(30, len(sections_found) * 6)
    action_score = min(20, len(verbs_found) * 3)
    metrics_score = 15 if has_metrics else 4
    bullet_score = min(10, len(bullet_lines) * 2)
    structure_score = 10 if len(raw.splitlines()) >= 12 else 5
    total = min(100, max(10, sections_score + action_score + metrics_score + bullet_score + structure_score + length_score))

    suggestions = []
    if 'summary' not in sections_found:
        suggestions.append('Add a concise 2–3 sentence Professional Summary near the top.')
    if 'skills' not in sections_found:
        suggestions.append('Include a dedicated Skills section with role-specific technologies.')
    if not has_metrics:
        suggestions.append('Quantify impact in bullets using numbers (%, latency, revenue, time saved, users).')
    if len(verbs_found) < 4:
        suggestions.append('Start bullet points with strong action verbs (Built, Reduced, Deployed, Automated).')
    if words < 200:
        suggestions.append('Resume is very brief — add 1–2 detailed projects or work bullets.')

    # --- Deterministic deep analysis (real line-level evidence, zero guesses) ---
    metric_re = re.compile(r'\d+[%xKMB+]|\$\d+|\d+\s*(users|ms|sec|seconds|minutes|hours|days|weeks|months|projects|clients|teams|requests|percent)', re.I)
    weak_openers = [
        'helped with', 'helped to', 'responsible for', 'worked on', 'assisted with',
        'assisted in', 'tasked with', 'involved in', 'participated in', 'duties included',
        'in charge of', 'handled', 'tried to',
    ]
    filler_catalog = weak_openers + [
        'team player', 'hardworking', 'hard-working', 'detail-oriented', 'self-starter',
        'go-getter', 'synergy', 'passionate about', 'results-driven', 'think outside the box',
        'fast learner', 'motivated individual',
    ]
    strong_set = set(action_verbs + [
        'architected', 'launched', 'delivered', 'streamlined', 'refactored', 'migrated',
        'scaled', 'resolved', 'engineered', 'authored', 'spearheaded', 'published',
        'accelerated', 'eliminated', 'integrated', 'maintained', 'tested', 'configured',
    ])

    bullet_analysis = []
    bullet_word_counts = []
    for bl in bullet_lines[:10]:
        cleaned = re.sub(r'^[-•*▪●]+\s*', '', bl).strip()
        if not cleaned:
            continue
        bw = len(cleaned.split())
        bullet_word_counts.append(bw)
        cl = cleaned.lower()
        first_word = re.sub(r'[^a-z]', '', cl.split()[0]) if cl.split() else ''
        b_has_metric = bool(metric_re.search(cleaned))
        b_weak = next((p for p in weak_openers if cl.startswith(p) or (' ' + p + ' ') in (' ' + cl[:40] + ' ')), None)
        b_strong_verb = (first_word in strong_set) and not b_weak
        b_too_long = bw > 28
        if b_weak:
            status = 'weak_verb'
            note = f'Starts with "{b_weak}" — replace with a direct action verb.'
        elif not b_has_metric:
            status = 'needs_metric'
            note = 'Add a number (%, count, latency, or time saved) to show impact.'
        elif b_too_long:
            status = 'too_long'
            note = f'{bw} words — tighten to under 28 words for faster scanning.'
        elif not b_strong_verb:
            status = 'weak_verb'
            note = 'Open with a stronger verb such as Built, Reduced, or Automated.'
        else:
            status = 'strong'
            note = 'Clear opener, strong verb, and measurable outcome.'
        bullet_analysis.append({
            'text': cleaned[:170] + ('...' if len(cleaned) > 170 else ''),
            'word_count': bw,
            'has_metric': b_has_metric,
            'has_strong_verb': b_strong_verb,
            'weak_opener': b_weak,
            'too_long': b_too_long,
            'status': status,
            'note': note,
        })

    # Contact completeness check
    has_email = bool(re.search(r'[\w\.-]+@[\w\.-]+\.\w+', raw))
    has_phone = bool(re.search(r'\+?\d[\d\s\-()]{7,}\d', raw))
    has_linkedin = bool(re.search(r'linkedin\.com/in/|\blinkedin\b', lower))
    has_github = bool(re.search(r'github\.com/|\bgithub\b|\bportfolio\b', lower))
    contact_checks = [
        {'key': 'email', 'label': 'Email address', 'found': has_email},
        {'key': 'phone', 'label': 'Phone number', 'found': has_phone},
        {'key': 'linkedin', 'label': 'LinkedIn', 'found': has_linkedin},
        {'key': 'github', 'label': 'GitHub or portfolio', 'found': has_github},
    ]

    # Repeated action verbs (>= 2 occurrences)
    repeated_verbs = []
    for v in sorted(strong_set):
        cnt = len(re.findall(r'\b' + re.escape(v) + r'\b', lower))
        if cnt >= 2:
            repeated_verbs.append({'verb': v, 'count': cnt})
    repeated_verbs.sort(key=lambda x: (-x['count'], x['verb']))
    repeated_verbs = repeated_verbs[:6]

    # First-person pronouns (typically avoided in formal resumes)
    pronouns_found = []
    for pr in ['i', 'my', 'me', 'we', 'our']:
        cnt = len(re.findall(r'\b' + pr + r'\b', lower))
        if cnt > 0:
            pronouns_found.append({'word': pr, 'count': cnt})

    # Filler & cliché phrases
    filler_phrases = [p for p in filler_catalog if re.search(r'\b' + re.escape(p) + r'\b', lower)]

    avg_bullet_words = round(sum(bullet_word_counts) / len(bullet_word_counts)) if bullet_word_counts else 0
    if words <= 550:
        est_pages = '1 page'
    elif words <= 1050:
        est_pages = '1 to 2 pages'
    else:
        est_pages = '2+ pages'

    deep_analysis = {
        'contact_checks': contact_checks,
        'bullet_analysis': bullet_analysis,
        'repeated_verbs': repeated_verbs,
        'pronouns_found': pronouns_found,
        'filler_phrases': filler_phrases[:8],
        'avg_bullet_words': avg_bullet_words,
        'estimated_pages': est_pages,
    }

    if repeated_verbs:
        top_v = repeated_verbs[0]
        suggestions.append(f'Vary repeated verb "{top_v["verb"]}" (used {top_v["count"]} times).')
    if pronouns_found:
        suggestions.append('Remove first-person pronouns (I, my, we) so bullets stay concise.')
    if filler_phrases:
        suggestions.append(f'Replace vague phrases such as "{filler_phrases[0]}" with concrete results.')
    if not has_linkedin and not has_github:
        suggestions.append('Add a LinkedIn or GitHub link in your contact header.')

    grade = 'Excellent' if total >= 80 else ('Good' if total >= 65 else ('Needs Work' if total >= 45 else 'Critical'))
    return {
        'ats_score': total,
        'parts': [
            {'key': 'sections', 'label': 'Resume sections', 'points': sections_score, 'max': 30},
            {'key': 'action_verbs', 'label': 'Action verbs', 'points': action_score, 'max': 20},
            {'key': 'metrics', 'label': 'Results with numbers', 'points': metrics_score, 'max': 15},
            {'key': 'bullets', 'label': 'Bullet points', 'points': bullet_score, 'max': 10},
            {'key': 'structure', 'label': 'Structure', 'points': structure_score, 'max': 10},
            {'key': 'length', 'label': 'Length', 'points': length_score, 'max': 15},
        ],
        'grade': grade,
        'word_count': words,
        'sections_found': sections_found,
        'action_verbs_found': verbs_found,
        'has_quantified_metrics': has_metrics,
        'bullet_count': len(bullet_lines),
        'suggestions': suggestions,
        'deep_analysis': deep_analysis,
    }


def quick_ats_score(text: str) -> int:
    """Return numeric 0-100 ATS score for raw text."""
    return score_ats(text).get('ats_score', 0)

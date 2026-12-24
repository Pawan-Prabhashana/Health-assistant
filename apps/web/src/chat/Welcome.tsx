import { useConfig } from '../api/queries';
import { Icon, type IconName } from '../ui/Icon';
import styles from './Welcome.module.css';

interface Sign {
  icon: IconName;
  si: string;
  ta: string;
  en: string;
  question: string;
}

// Signs in Sri Lankan hospitals carry all three languages, in this order.
const SIGNS: Sign[] = [
  {
    icon: 'clock',
    si: 'රෝගීන් බැලීමේ වේලාවන්',
    ta: 'பார்வையாளர் நேரம்',
    en: 'Visiting hours',
    question: 'What are the visiting hours?',
  },
  {
    icon: 'cross',
    si: 'සායන සහ අංශ',
    ta: 'கிளினிக்குகள் மற்றும் பிரிவுகள்',
    en: 'Clinics and departments',
    question: 'What departments and services do you have?',
  },
  {
    icon: 'calendar',
    si: 'මගේ ඊළඟ හමුවීම',
    ta: 'எனது அடுத்த சந்திப்பு',
    en: 'My next appointment',
    question: 'When is my next appointment?',
  },
  {
    icon: 'bed',
    si: 'රෝහලට ඇතුළත් වීම',
    ta: 'மருத்துவமனையில் அனுமதி',
    en: 'Being admitted',
    question: 'How does admission work and what should I bring?',
  },
  {
    icon: 'parking',
    si: 'වාහන නැවැත්වීම',
    ta: 'வாகன நிறுத்தம்',
    en: 'Parking',
    question: 'Where can I park?',
  },
];

export function Welcome({ onAsk }: { onAsk: (question: string) => void }) {
  const { data: config } = useConfig();
  const hospital = config?.hospital_name ?? 'the hospital';

  return (
    <div className={styles.scroll}>
      <div className={styles.welcome}>
        <h1 className={styles.greeting}>
          <span lang="si">ආයුබෝවන්</span>
          <span lang="ta">வணக்கம்</span>
          <span>Welcome</span>
        </h1>
        <p className={styles.intro}>
          {config?.assistant_mode === 'demo'
            ? `Ask about ${hospital}. This demo understands English and quotes the hospital handbook.`
            : `Ask about ${hospital} in Sinhala, Tamil, or English.`}
        </p>
        <ul className={styles.board}>
          {SIGNS.map((sign) => (
            <li key={sign.en}>
              <button
                type="button"
                className={styles.sign}
                onClick={() => {
                  onAsk(sign.question);
                }}
              >
                <span className={styles.pictogram}>
                  <Icon name={sign.icon} size={30} />
                </span>
                <span className={styles.words}>
                  <span lang="si" className={styles.local}>
                    {sign.si}
                  </span>
                  <span lang="ta" className={styles.local}>
                    {sign.ta}
                  </span>
                  <span className={styles.english}>{sign.en}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
